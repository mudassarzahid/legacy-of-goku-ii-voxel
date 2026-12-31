#include "render/Shader.h"

#include <vector>

namespace log2v {
namespace {

unsigned compile(GLenum stage, const char* source, const char* debug_name,
                 std::string* error) {
    const unsigned shader = glCreateShader(stage);
    glShaderSource(shader, 1, &source, nullptr);
    glCompileShader(shader);
    GLint ok = 0;
    glGetShaderiv(shader, GL_COMPILE_STATUS, &ok);
    if (!ok) {
        GLint length = 0;
        glGetShaderiv(shader, GL_INFO_LOG_LENGTH, &length);
        std::vector<char> log(length > 1 ? length : 1);
        glGetShaderInfoLog(shader, length, nullptr, log.data());
        if (error) {
            *error = std::string(debug_name) + " (" +
                (stage == GL_VERTEX_SHADER ? "vertex" : "fragment") + "): " + log.data();
        }
        glDeleteShader(shader);
        return 0;
    }
    return shader;
}

}  // namespace

ShaderProgram::~ShaderProgram() { destroy(); }

void ShaderProgram::destroy() {
    if (program_) {
        glDeleteProgram(program_);
        program_ = 0;
    }
}

bool ShaderProgram::build(const char* vertex_source, const char* fragment_source,
                          const char* debug_name, std::string* error) {
    const unsigned vs = compile(GL_VERTEX_SHADER, vertex_source, debug_name, error);
    if (!vs) return false;
    const unsigned fs = compile(GL_FRAGMENT_SHADER, fragment_source, debug_name, error);
    if (!fs) {
        glDeleteShader(vs);
        return false;
    }
    const unsigned program = glCreateProgram();
    glAttachShader(program, vs);
    glAttachShader(program, fs);
    // Fixed attribute slots shared by every pass, so mesh uploads do not need
    // to know which program is bound.
    glBindAttribLocation(program, 0, "aPos");
    glBindAttribLocation(program, 1, "aUV");
    glBindAttribLocation(program, 2, "aShade");
    glBindAttribLocation(program, 2, "aNormal");
    glBindAttribLocation(program, 3, "aLayer");
    glBindAttribLocation(program, 3, "aMat");
    glBindAttribLocation(program, 4, "aFade");
    glLinkProgram(program);
    glDeleteShader(vs);
    glDeleteShader(fs);

    GLint ok = 0;
    glGetProgramiv(program, GL_LINK_STATUS, &ok);
    if (!ok) {
        GLint length = 0;
        glGetProgramiv(program, GL_INFO_LOG_LENGTH, &length);
        std::vector<char> log(length > 1 ? length : 1);
        glGetProgramInfoLog(program, length, nullptr, log.data());
        if (error) *error = std::string(debug_name) + " (link): " + log.data();
        glDeleteProgram(program);
        return false;
    }
    program_ = program;
    return true;
}

int ShaderProgram::uniform(const char* name) const {
    return glGetUniformLocation(program_, name);
}

}  // namespace log2v
