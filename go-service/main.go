package main

import (
    "context"
    "fmt"
    "log"
    "net"
    "os"
    "runtime"
    "sync"
    "time"

    "google.golang.org/grpc"
    
    "image-comparison-go/internal/milvus"
    "image-comparison-go/internal/services"
    
    imagePb "image-comparison-go/proto"
)

type ImageServiceServer struct {
    imagePb.UnimplementedImageServiceServer
    milvusClient   *milvus.Client
    featureService *services.FeatureService
    workerPool     chan struct{} // Семафор для ограничения горутин
}

func main() {
    // Получаем переменные окружения
    milvusHost := getEnv("MILVUS_HOST", "localhost")
    milvusPort := getEnv("MILVUS_PORT", "19530")
    pythonServiceAddr := getEnv("PYTHON_SERVICE_ADDR", "localhost:8081")
    grpcPort := getEnv("GRPC_PORT", "8080")

    // Инициализируем Milvus клиент
    milvusClient, err := milvus.NewClient(milvusHost, milvusPort)
    if err != nil {
        log.Fatalf("Failed to initialize Milvus client: %v", err)
    }
    defer milvusClient.Close()

    // Загружаем коллекцию с retry-логикой
    ctx := context.Background()
    if err := milvusClient.LoadCollectionWithRetry(ctx, 5); err != nil {
        log.Fatalf("Failed to load Milvus collection after retries: %v", err)
    }

    // Инициализируем сервис для работы с признаками
    featureService, err := services.NewFeatureService(pythonServiceAddr)
    if err != nil {
        log.Fatalf("Failed to initialize feature service: %v", err)
    }
    defer featureService.Close()

    // Создаем worker pool
    maxWorkers := runtime.NumCPU() * 2
    if maxWorkers > 20 { // Ограничиваем максимум
        maxWorkers = 20
    }
    workerPool := make(chan struct{}, maxWorkers)

    // Создаем gRPC сервер
    server := &ImageServiceServer{
        milvusClient:   milvusClient,
        featureService: featureService,
        workerPool:     workerPool,
    }

    // Настраиваем gRPC сервер
    lis, err := net.Listen("tcp", ":"+grpcPort)
    if err != nil {
        log.Fatalf("Failed to listen: %v", err)
    }

    grpcServer := grpc.NewServer(
        grpc.MaxRecvMsgSize(50*1024*1024), // 50MB
        grpc.MaxSendMsgSize(50*1024*1024), // 50MB
    )
    imagePb.RegisterImageServiceServer(grpcServer, server)

    log.Printf("Starting gRPC server on port %s with %d max workers", grpcPort, maxWorkers)
    if err := grpcServer.Serve(lis); err != nil {
        log.Fatalf("Failed to serve gRPC: %v", err)
    }
}

func (s *ImageServiceServer) HealthCheck(ctx context.Context, req *imagePb.HealthCheckRequest) (*imagePb.HealthCheckResponse, error) {
    // Проверяем Milvus
    _, err := s.milvusClient.GetCollectionStats(ctx)
    servicesStatus := make(map[string]string)
    
    if err != nil {
        servicesStatus["milvus"] = "unhealthy: " + err.Error()
    } else {
        servicesStatus["milvus"] = "healthy"
    }

    // Проверяем Python сервис
    ctxTimeout, cancel := context.WithTimeout(ctx, 5*time.Second)
    defer cancel()
    
    if err := s.featureService.HealthCheck(ctxTimeout); err != nil {
        servicesStatus["python_service"] = "unhealthy: " + err.Error()
    } else {
        servicesStatus["python_service"] = "healthy"
    }

    return &imagePb.HealthCheckResponse{
        Status:         "healthy",
        ServicesStatus: servicesStatus,
    }, nil
}

func (s *ImageServiceServer) IndexImage(ctx context.Context, req *imagePb.IndexImageRequest) (*imagePb.IndexImageResponse, error) {
    // Создаем контекст с таймаутом
    ctxTimeout, cancel := context.WithTimeout(ctx, 60*time.Second)
    defer cancel()

    // Извлекаем признаки через Python сервис
    features, err := s.featureService.ExtractFeatures(ctxTimeout, req.ImageData, req.Filename)
    if err != nil {
        return &imagePb.IndexImageResponse{
            Success: false,
            Error:   fmt.Sprintf("Failed to extract features: %v", err),
        }, nil
    }

    // Сохраняем в Milvus
    imagePath := req.ImagePath
    if imagePath == "" {
        imagePath = req.Filename
    }

    id, err := s.milvusClient.InsertFeatures(ctxTimeout, imagePath, req.Filename, features, "")
    if err != nil {
        return &imagePb.IndexImageResponse{
            Success: false,
            Error:   fmt.Sprintf("Failed to save to Milvus: %v", err),
        }, nil
    }

    return &imagePb.IndexImageResponse{
        Success:    true,
        Id:         id,
        ImagePath:  imagePath,
        Filename:   req.Filename,
        FeatureDim: int32(len(features)),
    }, nil
}

func (s *ImageServiceServer) SearchSimilar(ctx context.Context, req *imagePb.SearchSimilarRequest) (*imagePb.SearchSimilarResponse, error) {
    // Создаем контекст с таймаутом
    ctxTimeout, cancel := context.WithTimeout(ctx, 60*time.Second)
    defer cancel()

    // Извлекаем признаки
    features, err := s.featureService.ExtractFeatures(ctxTimeout, req.ImageData, req.Filename)
    if err != nil {
        return &imagePb.SearchSimilarResponse{
            Success: false,
            Error:   fmt.Sprintf("Failed to extract features: %v", err),
        }, nil
    }

    // Ищем похожие изображения
    results, err := s.milvusClient.SearchSimilar(ctxTimeout, features, int(req.Limit), req.Threshold)
    if err != nil {
        return &imagePb.SearchSimilarResponse{
            Success: false,
            Error:   fmt.Sprintf("Failed to search: %v", err),
        }, nil
    }

    // Конвертируем результаты
    var pbResults []*imagePb.SimilarImage
    for _, result := range results {
        pbResults = append(pbResults, &imagePb.SimilarImage{
            Id:           result.ID,
            ImagePath:    result.ImagePath,
            Filename:     result.Filename,
            Similarity:   result.Similarity,
            HashFeatures: result.HashFeatures,
        })
    }

    return &imagePb.SearchSimilarResponse{
        Success:       true,
        QueryFilename: req.Filename,
        ResultsCount:  int32(len(results)),
        Results:       pbResults,
    }, nil
}

func (s *ImageServiceServer) CompareImages(ctx context.Context, req *imagePb.CompareImagesRequest) (*imagePb.CompareImagesResponse, error) {
    // Создаем контекст с таймаутом
    ctxTimeout, cancel := context.WithTimeout(ctx, 60*time.Second)
    defer cancel()

    // Сравниваем изображения через Python сервис
    resp, err := s.featureService.CompareComposite(ctxTimeout, req.ImageData1, req.ImageData2, req.Filename1, req.Filename2)
    if err != nil {
        return &imagePb.CompareImagesResponse{
            Success: false,
            Error:   fmt.Sprintf("Failed to compare: %v", err),
        }, nil
    }

    if !resp.Success {
        return &imagePb.CompareImagesResponse{
            Success: false,
            Error:   resp.Error,
        }, nil
    }

    return &imagePb.CompareImagesResponse{
        Success:           true,
        Filename1:         req.Filename1,
        Filename2:         req.Filename2,
        OverallSimilarity: resp.OverallSimilarity,
        DetailedScores:    resp.DetailedScores,
    }, nil
}

func (s *ImageServiceServer) BatchIndex(ctx context.Context, req *imagePb.BatchIndexRequest) (*imagePb.BatchIndexResponse, error) {
    // Обрабатываем изображения параллельно с ограничением
    var wg sync.WaitGroup
    results := make([]*imagePb.IndexResult, len(req.Images))
    
    for i, img := range req.Images {
        // Захватываем слот в worker pool
        s.workerPool <- struct{}{}
        wg.Add(1)
        
        go func(index int, imageData *imagePb.ImageData) {
            defer func() { 
                <-s.workerPool // Освобождаем слот
                wg.Done() 
            }()
            
            // Создаем контекст с таймаутом для каждой горутины
            ctxTimeout, cancel := context.WithTimeout(ctx, 60*time.Second)
            defer cancel()
            
            // Извлекаем признаки
            features, err := s.featureService.ExtractFeatures(ctxTimeout, imageData.Data, imageData.Filename)
            if err != nil {
                results[index] = &imagePb.IndexResult{
                    Filename: imageData.Filename,
                    Success:  false,
                    Error:    fmt.Sprintf("Failed to extract features: %v", err),
                }
                return
            }

            // Сохраняем в Milvus
            imagePath := imageData.ImagePath
            if imagePath == "" {
                imagePath = imageData.Filename
            }

            id, err := s.milvusClient.InsertFeatures(ctxTimeout, imagePath, imageData.Filename, features, "")
            if err != nil {
                results[index] = &imagePb.IndexResult{
                    Filename: imageData.Filename,
                    Success:  false,
                    Error:    fmt.Sprintf("Failed to save to Milvus: %v", err),
                }
                return
            }

            results[index] = &imagePb.IndexResult{
                Filename: imageData.Filename,
                Success:  true,
                Id:       id,
            }
        }(i, img)
    }

    wg.Wait()

    return &imagePb.BatchIndexResponse{
        Success:        true,
        ProcessedCount: int32(len(req.Images)),
        Results:        results,
    }, nil
}

func (s *ImageServiceServer) GetStats(ctx context.Context, req *imagePb.GetStatsRequest) (*imagePb.GetStatsResponse, error) {
    stats, err := s.milvusClient.GetCollectionStats(ctx)
    if err != nil {
        return &imagePb.GetStatsResponse{
            Success: false,
            Error:   err.Error(),
        }, nil
    }

    additionalStats := make(map[string]string)
    for k, v := range stats {
        if k != "collection_name" && k != "row_count" {
            additionalStats[k] = fmt.Sprintf("%v", v)
        }
    }

    return &imagePb.GetStatsResponse{
        Success:         true,
        CollectionName:  stats["collection_name"].(string),
        RowCount:        stats["row_count"].(int64),
        AdditionalStats: additionalStats,
    }, nil
}

func getEnv(key, defaultValue string) string {
    if value := os.Getenv(key); value != "" {
        return value
    }
    return defaultValue
}

func (s *ImageServiceServer) DropCollection(ctx context.Context, req *imagePb.DropCollectionRequest) (*imagePb.DropCollectionResponse, error) {
    err := s.milvusClient.DropCollection(ctx)
    if err != nil {
        return &imagePb.DropCollectionResponse{
            Success: false,
            Error:   fmt.Sprintf("Failed to drop collection: %v", err),
        }, nil
    }
    
    return &imagePb.DropCollectionResponse{
        Success: true,
    }, nil
}