#include "render/Mesh.h"

#include "render/ModelBatches.h"

#include <algorithm>
#include <vector>

#include <cstddef>
#include <cstdint>

namespace log2v {
namespace {

// Indices 0 1 2 0 2 3 for every quad, shared by all quad meshes (each VAO
// binds it; growing it replaces the store under the same name).
GLuint quad_indices(int quads) {
    static GLuint ebo = 0;
    static int capacity = 0;
    if (!ebo) glGenBuffers(1, &ebo);
    if (quads > capacity) {
        capacity = std::max(quads, capacity * 2);
        std::vector<std::uint32_t> idx(static_cast<std::size_t>(capacity) * 6);
        for (int q = 0; q < capacity; ++q) {
            const std::uint32_t b = static_cast<std::uint32_t>(q) * 4u;
            const std::size_t i = static_cast<std::size_t>(q) * 6;
            idx[i + 0] = b; idx[i + 1] = b + 1; idx[i + 2] = b + 2;
            idx[i + 3] = b; idx[i + 4] = b + 2; idx[i + 5] = b + 3;
        }
        glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, ebo);
        glBufferData(GL_ELEMENT_ARRAY_BUFFER, static_cast<GLsizeiptr>(idx.size() * sizeof(std::uint32_t)),
                     idx.data(), GL_STATIC_DRAW);
    }
    return ebo;
}

bool same(const Vertex& a, const Vertex& b) {
    return a.x == b.x && a.y == b.y && a.z == b.z && a.u == b.u && a.v == b.v && a.shade == b.shade;
}

bool same(const TileVertex& a, const TileVertex& b) {
    return a.x == b.x && a.y == b.y && a.z == b.z && a.u == b.u && a.v == b.v &&
           a.layer == b.layer && a.shade == b.shade && a.fade == b.fade;
}

}  // namespace

GpuMesh::~GpuMesh() { destroy(); }

void GpuMesh::ensure(Layout layout) {
    if (vao_) return;
    glGenVertexArrays(1, &vao_);
    glGenBuffers(1, &vbo_);
    glBindVertexArray(vao_);
    glBindBuffer(GL_ARRAY_BUFFER, vbo_);
    if (layout == Layout::Tile) {
        constexpr GLsizei stride = sizeof(TileVertex);
        glEnableVertexAttribArray(0);
        glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, stride,
                              reinterpret_cast<void*>(offsetof(TileVertex, x)));
        glEnableVertexAttribArray(1);
        glVertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, stride,
                              reinterpret_cast<void*>(offsetof(TileVertex, u)));
        glEnableVertexAttribArray(2);
        glVertexAttribPointer(2, 1, GL_FLOAT, GL_FALSE, stride,
                              reinterpret_cast<void*>(offsetof(TileVertex, shade)));
        glEnableVertexAttribArray(3);
        glVertexAttribPointer(3, 1, GL_FLOAT, GL_FALSE, stride,
                              reinterpret_cast<void*>(offsetof(TileVertex, layer)));
        glEnableVertexAttribArray(4);
        glVertexAttribPointer(4, 1, GL_FLOAT, GL_FALSE, stride,
                              reinterpret_cast<void*>(offsetof(TileVertex, fade)));
    } else {
        constexpr GLsizei stride = sizeof(Vertex);
        glEnableVertexAttribArray(0);
        glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, stride,
                              reinterpret_cast<void*>(offsetof(Vertex, x)));
        glEnableVertexAttribArray(1);
        glVertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, stride,
                              reinterpret_cast<void*>(offsetof(Vertex, u)));
        glEnableVertexAttribArray(2);
        glVertexAttribPointer(2, 1, GL_FLOAT, GL_FALSE, stride,
                              reinterpret_cast<void*>(offsetof(Vertex, shade)));
    }
    glBindVertexArray(0);
}

void GpuMesh::upload_bytes(const void* data, std::size_t bytes, int count) {
    glBindVertexArray(vao_);
    glBindBuffer(GL_ARRAY_BUFFER, vbo_);
    // Fresh storage every time ("orphaning"): writing into a buffer the GPU
    // may still be drawing from would wait for the previous frame.
    if (bytes > 0) {
        glBufferData(GL_ARRAY_BUFFER, static_cast<GLsizeiptr>(bytes), data, GL_DYNAMIC_DRAW);
    }
    glBindVertexArray(0);
    count_ = count;
    quad_count_ = glass_quads_ = 0;
}

void GpuMesh::upload(const std::vector<Vertex>& vertices) {
    ensure(Layout::Basic);
    upload_bytes(vertices.data(), vertices.size() * sizeof(Vertex),
                 static_cast<int>(vertices.size()));
}

void GpuMesh::upload(const std::vector<TileVertex>& vertices) {
    ensure(Layout::Tile);
    upload_bytes(vertices.data(), vertices.size() * sizeof(TileVertex),
                 static_cast<int>(vertices.size()));
}

template <class V>
bool GpuMesh::upload_quads_impl(const std::vector<V>& vertices, Layout layout) {
    if (vertices.empty() || vertices.size() % 6 != 0) return false;
    const std::size_t quads = vertices.size() / 6;
    std::vector<V> packed(quads * 4);
    for (std::size_t q = 0; q < quads; ++q) {
        const V* t = &vertices[q * 6];
        if (!same(t[3], t[0]) || !same(t[4], t[2])) {
            return false;
        }
        V* o = &packed[q * 4];
        o[0] = t[0]; o[1] = t[1]; o[2] = t[2]; o[3] = t[5];
    }
    ensure(layout);
    const GLuint ebo = quad_indices(static_cast<int>(quads));
    upload_bytes(packed.data(), packed.size() * sizeof(V), static_cast<int>(vertices.size()));
    glBindVertexArray(vao_);
    glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, ebo);
    glBindVertexArray(0);
    quad_count_ = static_cast<int>(quads);
    return true;
}

void GpuMesh::upload_quads(const std::vector<Vertex>& vertices) {
    if (!upload_quads_impl(vertices, Layout::Basic)) upload(vertices);
}

std::vector<Vertex> GpuMesh::pack_quads(const std::vector<Vertex>& vertices) {
    if (vertices.empty() || vertices.size() % 6 != 0) return {};
    const std::size_t quads = vertices.size() / 6;
    std::vector<Vertex> packed(quads * 4);
    for (std::size_t q = 0; q < quads; ++q) {
        const Vertex* t = &vertices[q * 6];
        if (!same(t[3], t[0]) || !same(t[4], t[2])) return {};
        Vertex* o = &packed[q * 4];
        o[0] = t[0]; o[1] = t[1]; o[2] = t[2]; o[3] = t[5];
    }
    return packed;
}

void GpuMesh::upload_packed_quads(const std::vector<Vertex>& packed, int glass) {
    if (packed.empty() || packed.size() % 4 != 0) return;
    const std::size_t quads = packed.size() / 4;
    ensure(Layout::Basic);
    const GLuint ebo = quad_indices(static_cast<int>(quads));
    upload_bytes(packed.data(), packed.size() * sizeof(Vertex), static_cast<int>(quads * 6));
    glBindVertexArray(vao_);
    glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, ebo);
    glBindVertexArray(0);
    quad_count_ = static_cast<int>(quads);
    glass_quads_ = glass;
}

void GpuMesh::upload_quads(const std::vector<TileVertex>& vertices) {
    if (!upload_quads_impl(vertices, Layout::Tile)) upload(vertices);
}

void GpuMesh::draw() const {
    if (!vao_ || count_ == 0) return;
    glBindVertexArray(vao_);
    if (quad_count_ > 0) {
        glDrawElements(GL_TRIANGLES, (quad_count_ - glass_quads_) * 6, GL_UNSIGNED_INT, nullptr);
    } else {
        glDrawArrays(GL_TRIANGLES, 0, count_);
    }
    glBindVertexArray(0);
}

void GpuMesh::draw_many(int copies) const {
    if (!vao_ || count_ == 0) return;
    glBindVertexArray(vao_);
    if (quad_count_ > 0) {
        glDrawElementsInstanced(GL_TRIANGLES, (quad_count_ - glass_quads_) * 6, GL_UNSIGNED_INT, nullptr, copies);
    } else {
        glDrawArraysInstanced(GL_TRIANGLES, 0, count_, copies);
    }
    glBindVertexArray(0);
}

void ModelBatches::set(int uniform, const Vec3* at, int n) { glUniform3fv(uniform, n, &at->x); }

void GpuMesh::draw_glass() const { draw_range((quad_count_ - glass_quads_) * 6, glass_quads_ * 6); }

void GpuMesh::draw_range(int first, int count) const {
    if (!vao_ || count <= 0 || first < 0 || first + count > count_) return;
    glBindVertexArray(vao_);
    if (quad_count_ > 0) {
        // Shared index i is triangle vertex i of the layout the mesh came in.
        glDrawElements(GL_TRIANGLES, count, GL_UNSIGNED_INT,
                       reinterpret_cast<const void*>(static_cast<std::uintptr_t>(first) * sizeof(std::uint32_t)));
    } else {
        glDrawArrays(GL_TRIANGLES, first, count);
    }
    glBindVertexArray(0);
}

void GpuMesh::destroy() {
    if (vbo_) glDeleteBuffers(1, &vbo_);
    if (vao_) glDeleteVertexArrays(1, &vao_);
    vbo_ = vao_ = 0;
    count_ = quad_count_ = glass_quads_ = 0;
}

}  // namespace log2v
