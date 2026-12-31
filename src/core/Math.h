// Minimal linear algebra for the renderer. Column-major, OpenGL convention.
#pragma once

#include <array>
#include <cmath>

namespace log2v {

struct Vec3 {
    float x = 0, y = 0, z = 0;
    constexpr Vec3() noexcept = default;
    constexpr Vec3(float x_, float y_, float z_) noexcept : x(x_), y(y_), z(z_) {}
    Vec3 operator+(const Vec3& o) const { return {x + o.x, y + o.y, z + o.z}; }
    Vec3 operator-(const Vec3& o) const { return {x - o.x, y - o.y, z - o.z}; }
    Vec3 operator*(float s) const { return {x * s, y * s, z * s}; }
    Vec3& operator+=(const Vec3& o) { x += o.x; y += o.y; z += o.z; return *this; }
};

inline float dot(const Vec3& a, const Vec3& b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline Vec3 cross(const Vec3& a, const Vec3& b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
inline Vec3 normalize(const Vec3& v) {
    const float len = std::sqrt(dot(v, v));
    return len > 0 ? v * (1.0f / len) : Vec3{0, 0, 0};
}

// Column-major 4x4, m[col][row], matching GLSL/OpenGL expectations when
// uploaded with glUniformMatrix4fv(..., GL_FALSE, &m[0][0]).
struct Mat4 {
    std::array<std::array<float, 4>, 4> m{};

    static Mat4 identity() {
        Mat4 r;
        r.m[0][0] = r.m[1][1] = r.m[2][2] = r.m[3][3] = 1.0f;
        return r;
    }

    static Mat4 perspective(float fov_y_radians, float aspect, float near, float far) {
        const float f = 1.0f / std::tan(fov_y_radians * 0.5f);
        Mat4 r;
        r.m[0][0] = f / aspect;
        r.m[1][1] = f;
        r.m[2][2] = (far + near) / (near - far);
        r.m[2][3] = -1.0f;
        r.m[3][2] = (2.0f * far * near) / (near - far);
        return r;
    }

    static Mat4 ortho(float l, float r_, float b, float t, float near, float far) {
        Mat4 r = identity();
        r.m[0][0] = 2.0f / (r_ - l);
        r.m[1][1] = 2.0f / (t - b);
        r.m[2][2] = -2.0f / (far - near);
        r.m[3][0] = -(r_ + l) / (r_ - l);
        r.m[3][1] = -(t + b) / (t - b);
        r.m[3][2] = -(far + near) / (far - near);
        return r;
    }

    static Mat4 look_at(const Vec3& eye, const Vec3& target, const Vec3& up) {
        const Vec3 f = normalize(target - eye);
        const Vec3 s = normalize(cross(f, up));
        const Vec3 u = cross(s, f);
        Mat4 r = identity();
        r.m[0][0] = s.x; r.m[1][0] = s.y; r.m[2][0] = s.z;
        r.m[0][1] = u.x; r.m[1][1] = u.y; r.m[2][1] = u.z;
        r.m[0][2] = -f.x; r.m[1][2] = -f.y; r.m[2][2] = -f.z;
        r.m[3][0] = -dot(s, eye);
        r.m[3][1] = -dot(u, eye);
        r.m[3][2] = dot(f, eye);
        return r;
    }
};

inline Mat4 operator*(const Mat4& a, const Mat4& b) {
    Mat4 r;
    for (int c = 0; c < 4; ++c) {
        for (int row = 0; row < 4; ++row) {
            float sum = 0;
            for (int k = 0; k < 4; ++k) sum += a.m[k][row] * b.m[c][k];
            r.m[c][row] = sum;
        }
    }
    return r;
}

}  // namespace log2v
