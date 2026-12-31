#include <cuda_runtime.h>
#include <cublas_v2.h>
#include <cusolverDn.h>
#include <cstdio>
#include <vector>

namespace {
void set_error(char* out, size_t size, const char* message) {
    if (out && size) std::snprintf(out, size, "%s", message);
}
bool supported_device() {
    int count = 0;
    if (cudaGetDeviceCount(&count) != cudaSuccess || count < 1) return false;
    int device = 0;
    if (cudaGetDevice(&device) != cudaSuccess) device = 0;
    cudaDeviceProp prop{};
    if (cudaGetDeviceProperties(&prop, device) != cudaSuccess) return false;
    return prop.major > 7 || (prop.major == 7 && prop.minor >= 5);
}
}

extern "C" int filmtool_cusolver_available() {
    return supported_device() ? 1 : 0;
}

// Fit target = source * X using QR. Inputs are row-major RGB triples;
// output is a row-major 3x3 matrix (source channel, target channel).
extern "C" int filmtool_fit_rgb_matrix(
    const double* source, const double* target, size_t rows, double* output,
    char* error, size_t error_size) {
    if (!source || !target || !output || rows < 3 || rows > 10000000) {
        set_error(error, error_size, "invalid pointers or sample count");
        return 1;
    }
    if (!supported_device()) {
        set_error(error, error_size, "CUDA device with compute capability 7.5+ is required");
        return 2;
    }
    const int m = static_cast<int>(rows), n = 3, nrhs = 3;
    std::vector<double> a(rows * 3), b(rows * 3), solved(rows * 3);
    for (int r = 0; r < m; ++r) for (int c = 0; c < 3; ++c) {
        a[c * rows + r] = source[r * 3 + c];
        b[c * rows + r] = target[r * 3 + c];
    }

    double *dA = nullptr, *dB = nullptr, *dTau = nullptr, *dWork = nullptr;
    int *dInfo = nullptr;
    cusolverDnHandle_t solver = nullptr;
    cublasHandle_t blas = nullptr;
    int lwork = 0, info = 0, result = 0;
    auto cleanup = [&]() {
        if (dWork) cudaFree(dWork);
        if (dInfo) cudaFree(dInfo);
        if (dTau) cudaFree(dTau);
        if (dB) cudaFree(dB);
        if (dA) cudaFree(dA);
        if (blas) cublasDestroy(blas);
        if (solver) cusolverDnDestroy(solver);
    };

    if (cusolverDnCreate(&solver) != CUSOLVER_STATUS_SUCCESS ||
        cublasCreate(&blas) != CUBLAS_STATUS_SUCCESS ||
        cudaMalloc(reinterpret_cast<void**>(&dA), sizeof(double) * rows * 3) != cudaSuccess ||
        cudaMalloc(reinterpret_cast<void**>(&dB), sizeof(double) * rows * 3) != cudaSuccess ||
        cudaMalloc(reinterpret_cast<void**>(&dTau), sizeof(double) * 3) != cudaSuccess ||
        cudaMalloc(reinterpret_cast<void**>(&dInfo), sizeof(int)) != cudaSuccess) {
        set_error(error, error_size, "failed to initialize CUDA/cuSOLVER resources");
        result = 3; cleanup(); return result;
    }
    if (cudaMemcpy(dA, a.data(), sizeof(double) * rows * 3, cudaMemcpyHostToDevice) != cudaSuccess ||
        cudaMemcpy(dB, b.data(), sizeof(double) * rows * 3, cudaMemcpyHostToDevice) != cudaSuccess) {
        set_error(error, error_size, "failed to copy RGB samples to device");
        result = 4; cleanup(); return result;
    }
    if (cusolverDnDgeqrf_bufferSize(solver, m, n, dA, m, &lwork) != CUSOLVER_STATUS_SUCCESS ||
        cudaMalloc(reinterpret_cast<void**>(&dWork), sizeof(double) * lwork) != cudaSuccess) {
        set_error(error, error_size, "failed to allocate QR workspace");
        result = 5; cleanup(); return result;
    }
    if (cusolverDnDgeqrf(solver, m, n, dA, m, dTau, dWork, lwork, dInfo) != CUSOLVER_STATUS_SUCCESS ||
        cudaDeviceSynchronize() != cudaSuccess ||
        cudaMemcpy(&info, dInfo, sizeof(int), cudaMemcpyDeviceToHost) != cudaSuccess || info != 0) {
        set_error(error, error_size, "QR factorization failed");
        result = 6; cleanup(); return result;
    }
    if (cusolverDnDormqr_bufferSize(solver, CUBLAS_SIDE_LEFT, CUBLAS_OP_T,
            m, nrhs, n, dA, m, dTau, dB, m, &lwork) != CUSOLVER_STATUS_SUCCESS) {
        set_error(error, error_size, "failed to query Q-transpose workspace");
        result = 7; cleanup(); return result;
    }
    cudaFree(dWork); dWork = nullptr;
    if (cudaMalloc(reinterpret_cast<void**>(&dWork), sizeof(double) * lwork) != cudaSuccess ||
        cusolverDnDormqr(solver, CUBLAS_SIDE_LEFT, CUBLAS_OP_T, m, nrhs, n,
            dA, m, dTau, dB, m, dWork, lwork, dInfo) != CUSOLVER_STATUS_SUCCESS ||
        cudaDeviceSynchronize() != cudaSuccess ||
        cudaMemcpy(&info, dInfo, sizeof(int), cudaMemcpyDeviceToHost) != cudaSuccess || info != 0) {
        set_error(error, error_size, "Q-transpose application failed");
        result = 8; cleanup(); return result;
    }
    const double alpha = 1.0;
    if (cublasDtrsm(blas, CUBLAS_SIDE_LEFT, CUBLAS_FILL_MODE_UPPER,
            CUBLAS_OP_N, CUBLAS_DIAG_NON_UNIT, n, nrhs, &alpha,
            dA, m, dB, m) != CUBLAS_STATUS_SUCCESS ||
        cudaDeviceSynchronize() != cudaSuccess ||
        cudaMemcpy(solved.data(), dB, sizeof(double) * rows * 3, cudaMemcpyDeviceToHost) != cudaSuccess) {
        set_error(error, error_size, "triangular solve or result transfer failed");
        result = 9; cleanup(); return result;
    }
    for (int source_channel = 0; source_channel < 3; ++source_channel)
        for (int target_channel = 0; target_channel < 3; ++target_channel)
            output[source_channel * 3 + target_channel] =
                solved[target_channel * rows + source_channel];
    cleanup();
    return 0;
}
