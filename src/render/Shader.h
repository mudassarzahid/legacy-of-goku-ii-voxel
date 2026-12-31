#pragma once

#include <string>

#include "render/GlCommon.h"

namespace log2v {

class ShaderProgram {
public:
    ShaderProgram() = default;
    ~ShaderProgram();
    ShaderProgram(const ShaderProgram&) = delete;
    ShaderProgram& operator=(const ShaderProgram&) = delete;

    bool build(const char* vertex_source, const char* fragment_source,
               const char* debug_name, std::string* error);
    void destroy();
    void use() const { glUseProgram(program_); }
    unsigned id() const { return program_; }
    int uniform(const char* name) const;

private:
    unsigned program_ = 0;
};

}  // namespace log2v
