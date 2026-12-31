#import <AppKit/AppKit.h>

#include "app/FileDialog.h"

namespace log2v {

std::string pick_rom_file_mac() {
    @autoreleasepool {
        NSOpenPanel* panel = [NSOpenPanel openPanel];
        [panel setTitle:@"Choose your Legacy of Goku II .gba ROM"];
        [panel setMessage:@"Select your uncompressed .gba dump (USA ALFE or Europe ALFP)."];
        [panel setPrompt:@"Choose"];
        [panel setCanChooseFiles:YES];
        [panel setCanChooseDirectories:NO];
        [panel setAllowsMultipleSelection:NO];
        [panel setResolvesAliases:YES];
        if ([panel runModal] != NSModalResponseOK) return {};
        NSURL* url = [[panel URLs] firstObject];
        if (!url) return {};
        const char* utf8 = [[url path] UTF8String];
        return utf8 ? std::string(utf8) : std::string();
    }
}

}  // namespace log2v
