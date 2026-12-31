#include "render/GlCommon.h"

namespace log2v {

#if !defined(__APPLE__)
namespace gl {
#define LOG2V_GL_DEF(ret, name, args) ret(APIENTRYP name) args = nullptr;
LOG2V_GL_REQUIRED_FUNCS(LOG2V_GL_DEF)
LOG2V_GL_OPTIONAL_FUNCS(LOG2V_GL_DEF)
#undef LOG2V_GL_DEF
}  // namespace gl
#endif

bool load_gl_functions(GlProcLookup lookup, std::string* error) {
#if defined(__APPLE__)
    (void)lookup;
    (void)error;
    return true;
#else
    if (!lookup) {
        if (error) *error = "OpenGL loader callback is null";
        return false;
    }
    std::string missing;
#define LOG2V_GL_LOAD_REQ(ret, name, args)                                             \
    ::log2v::gl::name = reinterpret_cast<ret(APIENTRYP) args>(lookup("gl" #name));     \
    if (!::log2v::gl::name) {                                                          \
        if (!missing.empty()) missing += ", ";                                         \
        missing += "gl" #name;                                                         \
    }
    LOG2V_GL_REQUIRED_FUNCS(LOG2V_GL_LOAD_REQ)
#undef LOG2V_GL_LOAD_REQ

#define LOG2V_GL_LOAD_OPT(ret, name, args)                                             \
    ::log2v::gl::name = reinterpret_cast<ret(APIENTRYP) args>(lookup("gl" #name));
    LOG2V_GL_OPTIONAL_FUNCS(LOG2V_GL_LOAD_OPT)
#undef LOG2V_GL_LOAD_OPT

    if (!missing.empty()) {
        if (error) *error = "missing OpenGL 3.2 functions: " + missing;
        return false;
    }
    return true;
#endif
}

}  // namespace log2v
