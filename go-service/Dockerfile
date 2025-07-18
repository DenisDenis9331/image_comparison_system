FROM golang:1.24-alpine AS builder

# Устанавливаем protobuf компилятор и плагины
RUN apk add --no-cache protobuf protobuf-dev bash
RUN go install google.golang.org/protobuf/cmd/protoc-gen-go@latest
RUN go install google.golang.org/grpc/cmd/protoc-gen-go-grpc@latest

WORKDIR /app

# Копируем go.mod и go.sum для кэширования зависимостей
COPY go.mod go.sum ./
RUN go mod download

# Копируем protobuf файлы и скрипт генерации
COPY proto/ ./proto/
COPY generate_proto.sh .

# Генерируем protobuf код
RUN chmod +x generate_proto.sh && ./generate_proto.sh

# Копируем исходный код
COPY . .

# Собираем приложение
RUN go build -o main .

FROM alpine:latest

# Устанавливаем необходимые сертификаты
RUN apk --no-cache add ca-certificates

WORKDIR /root/

# Копируем собранное приложение
COPY --from=builder /app/main .

# Экспонируем порт
EXPOSE 8080

# Запускаем приложение
CMD ["./main"]