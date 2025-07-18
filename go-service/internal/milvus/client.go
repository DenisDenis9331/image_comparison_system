package milvus

import (
    "context"
    "fmt"
    "log"
    "os"
    "strconv"
    "time"

    "github.com/milvus-io/milvus-sdk-go/v2/client"
    "github.com/milvus-io/milvus-sdk-go/v2/entity"
)

type Client struct {
    client         client.Client
    collectionName string
    vectorDim      int
}

type ImageRecord struct {
    ID           int64     `json:"id"`
    ImagePath    string    `json:"image_path"`
    Filename     string    `json:"filename"`
    Features     []float32 `json:"features"`
    HashFeatures string    `json:"hash_features"`
    Similarity   float32   `json:"similarity,omitempty"`
}

func NewClient(host string, port string) (*Client, error) {
    ctx := context.Background()
    
    c, err := client.NewGrpcClient(ctx, fmt.Sprintf("%s:%s", host, port))
    if err != nil {
        return nil, fmt.Errorf("failed to connect to Milvus: %v", err)
    }

    // Получаем размерность из переменной окружения
    vectorDim := 2048 // значение по умолчанию
    if dimStr := os.Getenv("VECTOR_DIMENSION"); dimStr != "" {
        if dim, err := strconv.Atoi(dimStr); err == nil && dim > 0 {
            vectorDim = dim
        }
    }

    return &Client{
        client:         c,
        collectionName: "image_features",
        vectorDim:      vectorDim,
    }, nil
}

func (c *Client) Close() {
    if c.client != nil {
        c.client.Close()
    }
}

func (c *Client) LoadCollectionWithRetry(ctx context.Context, maxRetries int) error {
    for i := 0; i < maxRetries; i++ {
        // Проверяем существование коллекции
        hasCollection, err := c.client.HasCollection(ctx, c.collectionName)
        if err != nil {
            log.Printf("Attempt %d: failed to check collection: %v", i+1, err)
            if i == maxRetries-1 {
                return fmt.Errorf("failed to check collection after %d attempts: %v", maxRetries, err)
            }
            time.Sleep(time.Duration(i+1) * 2 * time.Second)
            continue
        }

        if !hasCollection {
            log.Printf("Collection %s does not exist, creating...", c.collectionName)
            if err := c.createCollection(ctx); err != nil {
                log.Printf("Attempt %d: failed to create collection: %v", i+1, err)
                if i == maxRetries-1 {
                    return fmt.Errorf("failed to create collection after %d attempts: %v", maxRetries, err)
                }
                time.Sleep(time.Duration(i+1) * 2 * time.Second)
                continue
            }
        }

        // Загружаем коллекцию в память
        err = c.client.LoadCollection(ctx, c.collectionName, false)
        if err != nil {
            log.Printf("Attempt %d: failed to load collection: %v", i+1, err)
            if i == maxRetries-1 {
                return fmt.Errorf("failed to load collection after %d attempts: %v", maxRetries, err)
            }
            time.Sleep(time.Duration(i+1) * 2 * time.Second)
            continue
        }

        log.Printf("Collection %s loaded successfully", c.collectionName)
        return nil
    }
    return fmt.Errorf("failed to load collection after %d attempts", maxRetries)
}

func (c *Client) createCollection(ctx context.Context) error {
    // Определяем схему коллекции с динамической размерностью
    fields := []*entity.Field{
        {
            Name:       "id",
            DataType:   entity.FieldTypeInt64,
            PrimaryKey: true,
            AutoID:     true,
        },
        {
            Name:     "image_path",
            DataType: entity.FieldTypeVarChar,
            TypeParams: map[string]string{
                "max_length": "512",
            },
        },
        {
            Name:     "filename",
            DataType: entity.FieldTypeVarChar,
            TypeParams: map[string]string{
                "max_length": "256",
            },
        },
        {
            Name:     "features",
            DataType: entity.FieldTypeFloatVector,
            TypeParams: map[string]string{
                "dim": fmt.Sprintf("%d", c.vectorDim), // Динамическая размерность
            },
        },
        {
            Name:     "hash_features",
            DataType: entity.FieldTypeVarChar,
            TypeParams: map[string]string{
                "max_length": "128",
            },
        },
        {
            Name:     "created_at",
            DataType: entity.FieldTypeInt64,
        },
    }

    schema := &entity.Schema{
        CollectionName: c.collectionName,
        Description:    "Image similarity collection",
        Fields:         fields,
    }

    err := c.client.CreateCollection(ctx, schema, 1)
    if err != nil {
        return fmt.Errorf("failed to create collection: %v", err)
    }

    // Создаем индекс для векторного поиска
    index, err := entity.NewIndexFlat(entity.COSINE)
    if err != nil {
        return fmt.Errorf("failed to create index config: %v", err)
    }
    
    err = c.client.CreateIndex(ctx, c.collectionName, "features", index, false)
    if err != nil {
        return fmt.Errorf("failed to create index: %v", err)
    }

    log.Printf("Collection %s created successfully with vector dimension %d", c.collectionName, c.vectorDim)
    return nil
}

func (c *Client) InsertFeatures(ctx context.Context, imagePath, filename string, features []float32, hashFeatures string) (int64, error) {
    // Проверяем размерность
    if len(features) != c.vectorDim {
        return 0, fmt.Errorf("feature dimension mismatch: expected %d, got %d", c.vectorDim, len(features))
    }

    // Проверяем существование коллекции и создаем если нужно
    hasCollection, err := c.client.HasCollection(ctx, c.collectionName)
    if err != nil {
        return 0, fmt.Errorf("failed to check collection existence: %v", err)
    }

    if !hasCollection {
        log.Printf("Collection %s does not exist, creating...", c.collectionName)
        if err := c.createCollection(ctx); err != nil {
            return 0, fmt.Errorf("failed to create collection: %v", err)
        }
        
        // Загружаем коллекцию в память
        err = c.client.LoadCollection(ctx, c.collectionName, false)
        if err != nil {
            return 0, fmt.Errorf("failed to load collection: %v", err)
        }
        
        log.Printf("Collection %s created and loaded successfully", c.collectionName)
    }

    // Автоматически перестраиваем индекс при больших вставках
    if err := c.checkAndRebuildIndex(ctx); err != nil {
        log.Printf("Warning: failed to check/rebuild index: %v", err)
    }

    featuresColumn := entity.NewColumnFloatVector("features", c.vectorDim, [][]float32{features})
    imagePathColumn := entity.NewColumnVarChar("image_path", []string{imagePath})
    filenameColumn := entity.NewColumnVarChar("filename", []string{filename})
    hashFeaturesColumn := entity.NewColumnVarChar("hash_features", []string{hashFeatures})
    createdAtColumn := entity.NewColumnInt64("created_at", []int64{time.Now().UnixMilli()})

    result, err := c.client.Insert(ctx, c.collectionName, "",
        imagePathColumn, filenameColumn, featuresColumn, hashFeaturesColumn, createdAtColumn)
    if err != nil {
        return 0, fmt.Errorf("failed to insert data: %v", err)
    }

    err = c.client.Flush(ctx, c.collectionName, false)
    if err != nil {
        return 0, fmt.Errorf("failed to flush data: %v", err)
    }

    // Получаем ID из результата
    if result != nil {
        if idCol, ok := result.(*entity.ColumnInt64); ok && len(idCol.Data()) > 0 {
            insertedID := idCol.Data()[0]
            log.Printf("Inserted features for %s, ID: %d", filename, insertedID)
            return insertedID, nil
        }
    }

    log.Printf("Inserted features for %s successfully", filename)
    return time.Now().UnixMilli(), nil // Возвращаем timestamp как ID
}

func (c *Client) checkAndRebuildIndex(ctx context.Context) error {
    // Получаем статистику коллекции
    stats, err := c.client.GetCollectionStatistics(ctx, c.collectionName)
    if err != nil {
        return err
    }

    rowCountStr, exists := stats["row_count"]
    if !exists {
        return fmt.Errorf("row_count not found in collection statistics")
    }
    
    rowCount, err := strconv.ParseInt(rowCountStr, 10, 64)
    if err != nil {
        return fmt.Errorf("failed to parse row_count: %v", err)
    }

    // Если в коллекции больше 10000 записей, перестраиваем индекс
    if rowCount > 10000 {
        log.Printf("Collection has %d rows, rebuilding index...", rowCount)
        
        // Удаляем старый индекс
        err = c.client.DropIndex(ctx, c.collectionName, "features")
        if err != nil {
            log.Printf("Warning: failed to drop old index: %v", err)
        }

        // Создаем новый индекс (более эффективный для больших объемов)
        index, err := entity.NewIndexIvfFlat(entity.COSINE, 2048)
        if err != nil {
            return fmt.Errorf("failed to create index config: %v", err)
        }
        
        err = c.client.CreateIndex(ctx, c.collectionName, "features", index, false)
        if err != nil {
            return fmt.Errorf("failed to rebuild index: %v", err)
        }
        
        log.Printf("Index rebuilt successfully")
    }

    return nil
}

func (c *Client) SearchSimilar(ctx context.Context, queryFeatures []float32, limit int, threshold float32) ([]ImageRecord, error) {
    // Параметры поиска
    searchParams, err := entity.NewIndexFlatSearchParam()
    if err != nil {
        return nil, fmt.Errorf("failed to create search params: %v", err)
    }
    
    vectors := []entity.Vector{
        entity.FloatVector(queryFeatures),
    }

    // Выполняем поиск
    searchResult, err := c.client.Search(
        ctx,
        c.collectionName,
        []string{}, // пустой partition
        "",         // пустое выражение
        []string{"image_path", "filename", "hash_features"}, // поля для возврата
        vectors,
        "features", // поле для поиска
        entity.COSINE, // метрика
        limit,
        searchParams,
    )
    if err != nil {
        return nil, fmt.Errorf("failed to search: %v", err)
    }

    var results []ImageRecord
    for _, result := range searchResult {
        for i, score := range result.Scores {
            if score >= threshold {
                record := ImageRecord{
                    Similarity: score,
                }

                // Получаем ID из результата
                if result.IDs != nil {
                    if idCol, ok := result.IDs.(*entity.ColumnInt64); ok && i < len(idCol.Data()) {
                        record.ID = idCol.Data()[i]
                    }
                }

                // Извлекаем дополнительные поля из результата
                for _, field := range result.Fields {
                    switch field.Name() {
                    case "image_path":
                        if col, ok := field.(*entity.ColumnVarChar); ok && i < len(col.Data()) {
                            record.ImagePath = col.Data()[i]
                        }
                    case "filename":
                        if col, ok := field.(*entity.ColumnVarChar); ok && i < len(col.Data()) {
                            record.Filename = col.Data()[i]
                        }
                    case "hash_features":
                        if col, ok := field.(*entity.ColumnVarChar); ok && i < len(col.Data()) {
                            record.HashFeatures = col.Data()[i]
                        }
                    }
                }

                results = append(results, record)
            }
        }
    }

    return results, nil
}

func (c *Client) GetCollectionStats(ctx context.Context) (map[string]interface{}, error) {
    stats, err := c.client.GetCollectionStatistics(ctx, c.collectionName)
    if err != nil {
        return nil, fmt.Errorf("failed to get collection stats: %v", err)
    }

    rowCountStr, exists := stats["row_count"]
    if !exists {
        return nil, fmt.Errorf("row_count not found in collection statistics")
    }
    
    rowCount, err := strconv.ParseInt(rowCountStr, 10, 64)
    if err != nil {
        return nil, fmt.Errorf("failed to parse row_count: %v", err)
    }

    return map[string]interface{}{
        "collection_name": c.collectionName,
        "row_count":      rowCount,
        "vector_dim":     c.vectorDim,
    }, nil
}

func (c *Client) DropCollection(ctx context.Context) error {
    // Проверяем существование коллекции
    hasCollection, err := c.client.HasCollection(ctx, c.collectionName)
    if err != nil {
        return fmt.Errorf("failed to check collection existence: %v", err)
    }

    if !hasCollection {
        log.Printf("Collection %s does not exist, nothing to drop", c.collectionName)
        return nil
    }

    // Сначала освобождаем коллекцию из памяти
    err = c.client.ReleaseCollection(ctx, c.collectionName)
    if err != nil {
        log.Printf("Warning: failed to release collection: %v", err)
    }

    // Удаляем коллекцию
    err = c.client.DropCollection(ctx, c.collectionName)
    if err != nil {
        return fmt.Errorf("failed to drop collection: %v", err)
    }

    log.Printf("Collection %s dropped successfully", c.collectionName)
    return nil
}