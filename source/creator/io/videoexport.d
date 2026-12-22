/*
    Copyright © 2022, Inochi2D Project
    Distributed under the 2-Clause BSD License, see LICENSE file.
    
    Authors: Luna Nielsen
*/
module creator.io.videoexport;
import std.process;
import std.string;
import std.array;
import std.uni;
import std.stdio : writeln;
import i18n;
import std.path;
import creator.io.codeclist : ParsedVideoCodec, parseVideoCodecs;
import creator.io.ffmpegpath : incFindFFmpeg;

private {
    bool hasffmpeg;
    string ffmpegPath;
    VideoCodec[] codecs;

    bool parseEncoders(string output) {
        ParsedVideoCodec[] parsed;
        if (!parseVideoCodecs(output, parsed)) return false;

        VideoCodec[] detected;
        foreach (entry; parsed) {
            detected ~= VideoCodec(entry.tag, entry.name);
        }

        import std.algorithm.sorting : sort;
        sort!((a, b) => a.name < b.name)(detected);
        codecs = VideoCodec("auto", _("Automatic")) ~ detected;
        return true;
    }

    string[] incBuildFFmpegCommand(VideoExportSettings settings) {
        import std.conv : text;
        import std.format : format;
        string[] out_;
        string file = settings.file;
        switch(settings.codec) {
            case "png":
            case "jpeg":
            case "jpg":
            case "tga":
                file = stripExtension(settings.file)~"-%d"~extension(settings.file);
                break;
            default: 
                file = settings.file;
            break;
        }

        if (settings.codec == "auto") {
            out_ = [
                // Command
                ffmpegPath, 

                // Auto replace files
                "-y",

                // Accept RGBA encoded image data
                "-f", "rawvideo",
                "-vcodec", "rawvideo",
                "-pix_fmt", "rgba",

                // Video resolution 
                "-s", "%sx%s".format(settings.width, settings.height),

                // Framerate
                "-r", settings.framerate.text,
                
                // Piped from stdin
                "-i", "-", 

                // Amount of frames to export (should be auto calculated)
                "-vframes", settings.frames.text,

                // No audio
                "-an",

                // Pixel format
                "-pix_fmt", settings.transparency ? "yuva420p" : "yuv420p",

                // Output file
                file
            ];
        } else {
            out_ = [
                // Command
                ffmpegPath, 

                // Auto replace files
                "-y",

                // Accept RGBA encoded image data
                "-f", "rawvideo",
                "-vcodec", "rawvideo",
                "-pix_fmt", "rgba",

                // Video resolution 
                "-s", "%sx%s".format(settings.width, settings.height),
                
                // Framerate
                "-r", settings.framerate.text,
                
                // Piped from stdin
                "-i", "-", 

                // Amount of frames to export (should be auto calculated)
                "-vframes", settings.frames.text,

                // No audio
                "-an",

                "-pix_fmt", settings.transparency ? "yuva420p" : "yuv420p",
                
                // Video codec
                "-vcodec", settings.codec,

                // Output file
                file
            ];
        }

        // Adds additional user specified options if any
        string ffoptions = strip(settings.ffmpegOptions);
        if (ffoptions.length > 0) {
            out_ = out_[0..$-1]~ffoptions.split(" ")~out_[$-1]; 
        }
        
        return out_;
    }
}

class VideoEncodingContext {
private:
    VideoExportSettings settings;
    string[] ffmpegLaunchOptions;
    ProcessPipes ffmpegPipes;
    
    bool isAlive;
    string errors_;
    int encoded;

public:
    this(VideoExportSettings settings) {
        this.settings = settings;
        this.ffmpegLaunchOptions = incBuildFFmpegCommand(settings);
        try {
            this.ffmpegPipes = pipeProcess(
                this.ffmpegLaunchOptions, 
                Redirect.stdin, 
                null,
                Config(Config.Flags.suppressConsole)
            );
            isAlive = true;
        } catch (Exception ex) {
            errors_ ~= ex.msg;
            isAlive = false;
        }
    }

    /**
        Gets whatever errors FFMPEG reported
    */
    string errors() {
        return errors_;
    }

    /**
        Gets whether ffmpeg is in a good state
    */
    bool checkState() {
        return isAlive && !ffmpegPipes.stdin.error;
    }

    /**
        Encodes a frame
    */
    void encodeFrame(ubyte[] rgbadata) {
        try {

            // Discard stdout
            this.ffmpegPipes.stdin.rawWrite(rgbadata);
            this.ffmpegPipes.stdin.flush();
            encoded++;
        } catch(Exception ex) {
            errors_ ~= ex.msg;
            isAlive = false;
        }
    }

    /**
        Closes pipes
    */
    void end() {
        this.ffmpegPipes.stdin.close();
    }

    /**
        Encoding progress
    */
    float progress() {
        return cast(float)encoded/cast(float)settings.frames;
    }
}

struct VideoCodec {
    string tag;
    string name;
}

struct VideoExportSettings {
    string codec;
    int framerate;
    string file;

    int frames;

    float width;
    float height;

    bool transparency = false;

    string ffmpegOptions;
}

/**

*/
VideoEncodingContext incVideoExport(VideoExportSettings settings) {
    return new VideoEncodingContext(settings);
}

/**
    Whether we can export video
*/
bool incVideoCanExport() {
    return hasffmpeg && codecs.length > 0;
}

/**
    Gets the list of supported encoders
*/
ref VideoCodec[] incVideoCodecs() {
    return codecs;
}


/**
    Initlializes video export
*/
void incInitVideoExport() {
    try {
        // Always start it by its full path, a bare name could run a file from the project's folder.
        ffmpegPath = incFindFFmpeg();
        if (ffmpegPath.length == 0) return;

        auto output = execute([ffmpegPath, "-codecs"]);
        if (output.status == 0) {
            hasffmpeg = parseEncoders(output.output);
        }
    } catch (Exception ex) {
        hasffmpeg = false;
    }
}

