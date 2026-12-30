# Build from the repository root:  docker build -f kube-facade/Dockerfile .
FROM golang:1.26 AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY internal/ internal/
COPY kube-facade/ kube-facade/
RUN CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o /out/kube-facade ./kube-facade

FROM gcr.io/distroless/static:nonroot
COPY --from=build /out/kube-facade /kube-facade
USER 65532:65532
ENTRYPOINT ["/kube-facade"]
