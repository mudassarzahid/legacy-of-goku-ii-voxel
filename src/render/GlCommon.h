#pragma once

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <string>

#if defined(__APPLE__)
#define GL_SILENCE_DEPRECATION
#include <OpenGL/gl3.h>
#else
#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#ifdef near
#undef near
#endif
#ifdef far
#undef far
#endif
#endif
#include <GL/gl.h>

#ifndef APIENTRY
#define APIENTRY
#endif
#ifndef APIENTRYP
#define APIENTRYP APIENTRY*
#endif

using GLchar = char;
using GLsizeiptr = std::ptrdiff_t;
using GLintptr = std::ptrdiff_t;
using GLuint64 = std::uint64_t;

#ifndef GL_CLAMP_TO_EDGE
#define GL_CLAMP_TO_EDGE 0x812F
#endif
#ifndef GL_CLIP_DISTANCE0
#define GL_CLIP_DISTANCE0 0x3000
#endif
#ifndef GL_COLOR_ATTACHMENT0
#define GL_COLOR_ATTACHMENT0 0x8CE0
#endif
#ifndef GL_COMPARE_REF_TO_TEXTURE
#define GL_COMPARE_REF_TO_TEXTURE 0x884E
#endif
#ifndef GL_COMPILE_STATUS
#define GL_COMPILE_STATUS 0x8B81
#endif
#ifndef GL_CONSTANT_ALPHA
#define GL_CONSTANT_ALPHA 0x8003
#endif
#ifndef GL_DEPTH_ATTACHMENT
#define GL_DEPTH_ATTACHMENT 0x8D00
#endif
#ifndef GL_DEPTH_COMPONENT24
#define GL_DEPTH_COMPONENT24 0x81A6
#endif
#ifndef GL_DRAW_FRAMEBUFFER
#define GL_DRAW_FRAMEBUFFER 0x8CA9
#endif
#ifndef GL_DYNAMIC_DRAW
#define GL_DYNAMIC_DRAW 0x88E8
#endif
#ifndef GL_ELEMENT_ARRAY_BUFFER
#define GL_ELEMENT_ARRAY_BUFFER 0x8893
#endif
#ifndef GL_ARRAY_BUFFER
#define GL_ARRAY_BUFFER 0x8892
#endif
#ifndef GL_FRAGMENT_SHADER
#define GL_FRAGMENT_SHADER 0x8B30
#endif
#ifndef GL_FRAMEBUFFER
#define GL_FRAMEBUFFER 0x8D40
#endif
#ifndef GL_FRAMEBUFFER_BINDING
#define GL_FRAMEBUFFER_BINDING 0x8CA6
#endif
#ifndef GL_FRAMEBUFFER_COMPLETE
#define GL_FRAMEBUFFER_COMPLETE 0x8CD5
#endif
#ifndef GL_INFO_LOG_LENGTH
#define GL_INFO_LOG_LENGTH 0x8B84
#endif
#ifndef GL_LINK_STATUS
#define GL_LINK_STATUS 0x8B82
#endif
#ifndef GL_MAX_ARRAY_TEXTURE_LAYERS
#define GL_MAX_ARRAY_TEXTURE_LAYERS 0x88FF
#endif
#ifndef GL_MAX_TEXTURE_MAX_ANISOTROPY_EXT
#define GL_MAX_TEXTURE_MAX_ANISOTROPY_EXT 0x84FF
#endif
#ifndef GL_ONE_MINUS_CONSTANT_ALPHA
#define GL_ONE_MINUS_CONSTANT_ALPHA 0x8004
#endif
#ifndef GL_QUERY_RESULT
#define GL_QUERY_RESULT 0x8866
#endif
#ifndef GL_R8
#define GL_R8 0x8229
#endif
#ifndef GL_READ_FRAMEBUFFER
#define GL_READ_FRAMEBUFFER 0x8CA8
#endif
#ifndef GL_RENDERBUFFER
#define GL_RENDERBUFFER 0x8D41
#endif
#ifndef GL_RGBA16F
#define GL_RGBA16F 0x881A
#endif
#ifndef GL_RGBA8
#define GL_RGBA8 0x8058
#endif
#ifndef GL_STATIC_DRAW
#define GL_STATIC_DRAW 0x88E4
#endif
#ifndef GL_STREAM_DRAW
#define GL_STREAM_DRAW 0x88E0
#endif
#ifndef GL_TEXTURE0
#define GL_TEXTURE0 0x84C0
#endif
#ifndef GL_TEXTURE1
#define GL_TEXTURE1 0x84C1
#endif
#ifndef GL_TEXTURE2
#define GL_TEXTURE2 0x84C2
#endif
#ifndef GL_TEXTURE3
#define GL_TEXTURE3 0x84C3
#endif
#ifndef GL_TEXTURE4
#define GL_TEXTURE4 0x84C4
#endif
#ifndef GL_TEXTURE_2D_ARRAY
#define GL_TEXTURE_2D_ARRAY 0x8C1A
#endif
#ifndef GL_TEXTURE_COMPARE_FUNC
#define GL_TEXTURE_COMPARE_FUNC 0x884D
#endif
#ifndef GL_TEXTURE_COMPARE_MODE
#define GL_TEXTURE_COMPARE_MODE 0x884C
#endif
#ifndef GL_TEXTURE_MAX_ANISOTROPY_EXT
#define GL_TEXTURE_MAX_ANISOTROPY_EXT 0x84FE
#endif
#ifndef GL_TEXTURE_MAX_LEVEL
#define GL_TEXTURE_MAX_LEVEL 0x813D
#endif
#ifndef GL_TIME_ELAPSED
#define GL_TIME_ELAPSED 0x88BF
#endif
#ifndef GL_VERTEX_SHADER
#define GL_VERTEX_SHADER 0x8B31
#endif

// Core OpenGL 1.2-3.3 entry points used by the renderer (GL 1.1 comes from opengl32).
#define LOG2V_GL_REQUIRED_FUNCS(X)                                                                           \
    X(void, ActiveTexture, (GLenum texture))                                                                 \
    X(void, AttachShader, (GLuint program, GLuint shader))                                                   \
    X(void, BindAttribLocation, (GLuint program, GLuint index, const GLchar* name))                          \
    X(void, BindBuffer, (GLenum target, GLuint buffer))                                                      \
    X(void, BindFramebuffer, (GLenum target, GLuint framebuffer))                                            \
    X(void, BindRenderbuffer, (GLenum target, GLuint renderbuffer))                                          \
    X(void, BindVertexArray, (GLuint array))                                                                 \
    X(void, BlendColor, (GLfloat red, GLfloat green, GLfloat blue, GLfloat alpha))                           \
    X(void, BlitFramebuffer,                                                                                 \
      (GLint srcX0, GLint srcY0, GLint srcX1, GLint srcY1, GLint dstX0, GLint dstY0, GLint dstX1,           \
       GLint dstY1, GLbitfield mask, GLenum filter))                                                         \
    X(void, BufferData, (GLenum target, GLsizeiptr size, const void* data, GLenum usage))                    \
    X(GLenum, CheckFramebufferStatus, (GLenum target))                                                       \
    X(void, CompileShader, (GLuint shader))                                                                  \
    X(GLuint, CreateProgram, (void))                                                                         \
    X(GLuint, CreateShader, (GLenum type))                                                                   \
    X(void, DeleteBuffers, (GLsizei n, const GLuint* buffers))                                               \
    X(void, DeleteFramebuffers, (GLsizei n, const GLuint* framebuffers))                                     \
    X(void, DeleteProgram, (GLuint program))                                                                 \
    X(void, DeleteRenderbuffers, (GLsizei n, const GLuint* renderbuffers))                                   \
    X(void, DeleteShader, (GLuint shader))                                                                   \
    X(void, DeleteVertexArrays, (GLsizei n, const GLuint* arrays))                                           \
    X(void, DrawArraysInstanced, (GLenum mode, GLint first, GLsizei count, GLsizei instances))               \
    X(void, DrawElementsInstanced,                                                                           \
      (GLenum mode, GLsizei count, GLenum type, const void* indices, GLsizei instances))                     \
    X(void, EnableVertexAttribArray, (GLuint index))                                                         \
    X(void, FramebufferRenderbuffer,                                                                         \
      (GLenum target, GLenum attachment, GLenum renderbuffertarget, GLuint renderbuffer))                    \
    X(void, FramebufferTexture2D,                                                                            \
      (GLenum target, GLenum attachment, GLenum textarget, GLuint texture, GLint level))                     \
    X(void, GenBuffers, (GLsizei n, GLuint* buffers))                                                        \
    X(void, GenFramebuffers, (GLsizei n, GLuint* framebuffers))                                              \
    X(void, GenRenderbuffers, (GLsizei n, GLuint* renderbuffers))                                            \
    X(void, GenVertexArrays, (GLsizei n, GLuint* arrays))                                                    \
    X(void, GenerateMipmap, (GLenum target))                                                                 \
    X(GLint, GetAttribLocation, (GLuint program, const GLchar* name))                                        \
    X(void, GetProgramInfoLog, (GLuint program, GLsizei bufSize, GLsizei* length, GLchar* infoLog))          \
    X(void, GetProgramiv, (GLuint program, GLenum pname, GLint* params))                                     \
    X(void, GetShaderInfoLog, (GLuint shader, GLsizei bufSize, GLsizei* length, GLchar* infoLog))            \
    X(void, GetShaderiv, (GLuint shader, GLenum pname, GLint* params))                                       \
    X(GLint, GetUniformLocation, (GLuint program, const GLchar* name))                                       \
    X(void, LinkProgram, (GLuint program))                                                                   \
    X(void, RenderbufferStorage, (GLenum target, GLenum internalformat, GLsizei width, GLsizei height))      \
    X(void, ShaderSource, (GLuint shader, GLsizei count, const GLchar* const* string, const GLint* length))  \
    X(void, TexImage3D,                                                                                      \
      (GLenum target, GLint level, GLint internalformat, GLsizei width, GLsizei height, GLsizei depth,       \
       GLint border, GLenum format, GLenum type, const void* pixels))                                        \
    X(void, TexSubImage3D,                                                                                   \
      (GLenum target, GLint level, GLint xoffset, GLint yoffset, GLint zoffset, GLsizei width,               \
       GLsizei height, GLsizei depth, GLenum format, GLenum type, const void* pixels))                       \
    X(void, Uniform1f, (GLint location, GLfloat v0))                                                         \
    X(void, Uniform1i, (GLint location, GLint v0))                                                           \
    X(void, Uniform2f, (GLint location, GLfloat v0, GLfloat v1))                                             \
    X(void, Uniform3f, (GLint location, GLfloat v0, GLfloat v1, GLfloat v2))                                 \
    X(void, Uniform3fv, (GLint location, GLsizei count, const GLfloat* value))                               \
    X(void, Uniform4f, (GLint location, GLfloat v0, GLfloat v1, GLfloat v2, GLfloat v3))                     \
    X(void, Uniform4fv, (GLint location, GLsizei count, const GLfloat* value))                               \
    X(void, UniformMatrix3fv, (GLint location, GLsizei count, GLboolean transpose, const GLfloat* value))    \
    X(void, UniformMatrix4fv, (GLint location, GLsizei count, GLboolean transpose, const GLfloat* value))    \
    X(void, UseProgram, (GLuint program))                                                                    \
    X(void, VertexAttribPointer,                                                                             \
      (GLuint index, GLint size, GLenum type, GLboolean normalized, GLsizei stride, const void* pointer))

// Optional GL 3.3 / ARB_timer_query entry points (used only by LOG2V_PROFILE=1).
#define LOG2V_GL_OPTIONAL_FUNCS(X)                                                                           \
    X(void, GenQueries, (GLsizei n, GLuint* ids))                                                            \
    X(void, BeginQuery, (GLenum target, GLuint id))                                                          \
    X(void, EndQuery, (GLenum target))                                                                       \
    X(void, GetQueryObjectui64v, (GLuint id, GLenum pname, GLuint64* params))

namespace log2v::gl {
#define LOG2V_GL_DECL(ret, name, args) extern ret(APIENTRYP name) args;
LOG2V_GL_REQUIRED_FUNCS(LOG2V_GL_DECL)
LOG2V_GL_OPTIONAL_FUNCS(LOG2V_GL_DECL)
#undef LOG2V_GL_DECL
}  // namespace log2v::gl

#define glActiveTexture ::log2v::gl::ActiveTexture
#define glAttachShader ::log2v::gl::AttachShader
#define glBeginQuery ::log2v::gl::BeginQuery
#define glBindAttribLocation ::log2v::gl::BindAttribLocation
#define glBindBuffer ::log2v::gl::BindBuffer
#define glBindFramebuffer ::log2v::gl::BindFramebuffer
#define glBindRenderbuffer ::log2v::gl::BindRenderbuffer
#define glBindVertexArray ::log2v::gl::BindVertexArray
#define glBlendColor ::log2v::gl::BlendColor
#define glBlitFramebuffer ::log2v::gl::BlitFramebuffer
#define glBufferData ::log2v::gl::BufferData
#define glCheckFramebufferStatus ::log2v::gl::CheckFramebufferStatus
#define glCompileShader ::log2v::gl::CompileShader
#define glCreateProgram ::log2v::gl::CreateProgram
#define glCreateShader ::log2v::gl::CreateShader
#define glDeleteBuffers ::log2v::gl::DeleteBuffers
#define glDeleteFramebuffers ::log2v::gl::DeleteFramebuffers
#define glDeleteProgram ::log2v::gl::DeleteProgram
#define glDeleteRenderbuffers ::log2v::gl::DeleteRenderbuffers
#define glDeleteShader ::log2v::gl::DeleteShader
#define glDeleteVertexArrays ::log2v::gl::DeleteVertexArrays
#define glDrawArraysInstanced ::log2v::gl::DrawArraysInstanced
#define glDrawElementsInstanced ::log2v::gl::DrawElementsInstanced
#define glEnableVertexAttribArray ::log2v::gl::EnableVertexAttribArray
#define glEndQuery ::log2v::gl::EndQuery
#define glFramebufferRenderbuffer ::log2v::gl::FramebufferRenderbuffer
#define glFramebufferTexture2D ::log2v::gl::FramebufferTexture2D
#define glGenBuffers ::log2v::gl::GenBuffers
#define glGenFramebuffers ::log2v::gl::GenFramebuffers
#define glGenQueries ::log2v::gl::GenQueries
#define glGenRenderbuffers ::log2v::gl::GenRenderbuffers
#define glGenVertexArrays ::log2v::gl::GenVertexArrays
#define glGenerateMipmap ::log2v::gl::GenerateMipmap
#define glGetAttribLocation ::log2v::gl::GetAttribLocation
#define glGetProgramInfoLog ::log2v::gl::GetProgramInfoLog
#define glGetProgramiv ::log2v::gl::GetProgramiv
#define glGetQueryObjectui64v ::log2v::gl::GetQueryObjectui64v
#define glGetShaderInfoLog ::log2v::gl::GetShaderInfoLog
#define glGetShaderiv ::log2v::gl::GetShaderiv
#define glGetUniformLocation ::log2v::gl::GetUniformLocation
#define glLinkProgram ::log2v::gl::LinkProgram
#define glRenderbufferStorage ::log2v::gl::RenderbufferStorage
#define glShaderSource ::log2v::gl::ShaderSource
#define glTexImage3D ::log2v::gl::TexImage3D
#define glTexSubImage3D ::log2v::gl::TexSubImage3D
#define glUniform1f ::log2v::gl::Uniform1f
#define glUniform1i ::log2v::gl::Uniform1i
#define glUniform2f ::log2v::gl::Uniform2f
#define glUniform3f ::log2v::gl::Uniform3f
#define glUniform3fv ::log2v::gl::Uniform3fv
#define glUniform4f ::log2v::gl::Uniform4f
#define glUniform4fv ::log2v::gl::Uniform4fv
#define glUniformMatrix3fv ::log2v::gl::UniformMatrix3fv
#define glUniformMatrix4fv ::log2v::gl::UniformMatrix4fv
#define glUseProgram ::log2v::gl::UseProgram
#define glVertexAttribPointer ::log2v::gl::VertexAttribPointer
#endif

namespace log2v {

using GlProcLookup = void* (*)(const char*);
bool load_gl_functions(GlProcLookup lookup, std::string* error = nullptr);

inline void gl_check(const char* where) {
    const GLenum error = glGetError();
    if (error != GL_NO_ERROR) {
        std::fprintf(stderr, "[gl] error 0x%04X at %s\n", error, where);
    }
}

}  // namespace log2v
