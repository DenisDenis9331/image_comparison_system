package services

import (
    "context"
    "fmt"
    "time"

    "google.golang.org/grpc"
    "google.golang.org/grpc/credentials/insecure"
    "google.golang.org/grpc/keepalive"
    
    featurePb "image-comparison-go/proto"
)

type FeatureService struct {
    client featurePb.FeatureServiceClient
    conn   *grpc.ClientConn
}

func NewFeatureService(addr string) (*FeatureService, error) {
    kacp := keepalive.ClientParameters{
        Time:                30 * time.Second,
        Timeout:             10 * time.Second,
        PermitWithoutStream: false,
    }
    maxMsgSize := 50 * 1024 * 1024 // 50MB

    clientConn, err := grpc.NewClient(addr,
        grpc.WithTransportCredentials(insecure.NewCredentials()),
        grpc.WithKeepaliveParams(kacp),
        grpc.WithDefaultCallOptions(
            grpc.MaxCallRecvMsgSize(maxMsgSize),
            grpc.MaxCallSendMsgSize(maxMsgSize),
        ),
    )
    if err != nil {
        return nil, fmt.Errorf("failed to connect to feature service: %v", err)
    }

    client := featurePb.NewFeatureServiceClient(clientConn)

    return &FeatureService{
        client: client,
        conn:   clientConn,
    }, nil
}

func (fs *FeatureService) Close() {
    if fs.conn != nil {
        fs.conn.Close()
    }
}

func (fs *FeatureService) HealthCheck(ctx context.Context) error {
    req := &featurePb.HealthRequest{}
    
    resp, err := fs.client.HealthCheck(ctx, req)
    if err != nil {
        return fmt.Errorf("health check failed: %v", err)
    }

    if resp.Status != "healthy" {
        return fmt.Errorf("service is not healthy: %s", resp.Status)
    }

    return nil
}

func (fs *FeatureService) ExtractFeatures(ctx context.Context, imageData []byte, filename string) ([]float32, error) {
    req := &featurePb.ImageRequest{
        ImageData: imageData,
        Filename:  filename,
    }
    
    resp, err := fs.client.ExtractFeatures(ctx, req)
    if err != nil {
        return nil, fmt.Errorf("gRPC call failed: %v", err)
    }

    if !resp.Success {
        return nil, fmt.Errorf("feature extraction failed: %s", resp.Error)
    }

    return resp.Features, nil
}

func (fs *FeatureService) CompareComposite(ctx context.Context, imageData1, imageData2 []byte, filename1, filename2 string) (*featurePb.CompositeCompareResponse, error) {
    req := &featurePb.CompositeCompareRequest{
        ImageData1: imageData1,
        ImageData2: imageData2,
        Filename1:  filename1,
        Filename2:  filename2,
    }
    
    return fs.client.CompareComposite(ctx, req)
}