# Image Comparison System

This system extracts image features, indexes them in Milvus, and finds visually similar images. A Go gRPC service handles indexing and search. A Python service extracts ResNet-50 embeddings and performs detailed comparisons for the highest-ranked matches.

## Quick start

Clone this branch and start the services with Docker Compose.

```bash
git clone --branch feature/image_comparsion_system_with_go_python_and_milvus \
  https://github.com/DenisDenis9331/image_comparison_system.git
cd image_comparison_system
docker compose up --build -d
```

Once the services are running, start the interactive client from the repository root.

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install -r python-service/requirements.txt
python test_client.py
```

The client connects to the Go service on `localhost:8080` and the Python service on `localhost:8081`.

## Index images and run a hybrid comparison

At the client prompt, index your images in Milvus and then run the hybrid comparison on the same directory.

```text
batch /path/to/images
hybrid_batch /path/to/images results.csv
```

The hybrid comparison searches Milvus for similar images and sends the highest-ranked pairs to the Python service for a detailed comparison. The CSV report includes the Milvus scores and any detailed comparison results.

## Client commands

| Command | Description |
| --- | --- |
| `upload <image>` | Index one image in Milvus. |
| `batch <directory>` | Index supported images in the directory. |
| `search <image>` | Find up to five similar images with a score of at least 0.5. |
| `compare <image1> <image2>` | Compare two images and show the similarity scores. |
| `stats` | Show Milvus collection statistics. |
| `report_csv <directory> [output.csv]` | Export vector search matches to CSV. The default file is `similarity_report.csv`. |
| `report <directory>` | Print a summary of vector search matches. |
| `hybrid_batch <directory> [output.csv]` | Search Milvus, compare the top pairs in detail, and export the results. The default file is `hybrid_similarity_report.csv`. |
| `drop_collection` | Delete the Milvus collection and its indexed data. |
| `exit` | Close the client. |

## Environment variables

These are the service defaults when running outside Docker Compose.

| Variable | Default | Description |
| --- | --- | --- |
| `VECTOR_DIMENSION` | `2048` | Dimension of the feature vectors stored by the Go service. |
| `MILVUS_HOST` | `localhost` | Milvus hostname. |
| `MILVUS_PORT` | `19530` | Milvus gRPC port. |
| `GRPC_PORT` | `8080` (Go), `8081` (Python) | Listening port for each gRPC service. |
| `PYTHON_SERVICE_ADDR` | `localhost:8081` | Python service address used by the Go service. |

## Regenerate Protocol Buffer code

After changing a `.proto` file, run these commands from the repository root. Use an active Python environment with `grpcio-tools` installed and make sure `protoc`, `protoc-gen-go`, and `protoc-gen-go-grpc` are on your `PATH`.

```bash
(cd go-service && bash generate_proto.sh)
(cd python-service && python generate_proto.py)

mkdir -p client_proto
python -m grpc_tools.protoc \
  --proto_path=go-service/proto \
  --python_out=client_proto \
  --grpc_python_out=client_proto \
  go-service/proto/image_service.proto
python -m grpc_tools.protoc \
  --proto_path=python-service/proto \
  --python_out=client_proto \
  --grpc_python_out=client_proto \
  python-service/proto/feature_service.proto

docker compose up --build -d
```

## Roadmap

- Run feature extraction directly in the Go service using ONNX.
- Move feature extraction into Go to simplify deployment and reduce service overhead.
