/**
P12: Pose Landmarker e Hand Landmarker do MediaPipe chamados direto do D pela API C
(`libmediapipe`), como o Face Landmarker na P11. Lê as cenas de tools/p12_pose_maos.py e grava,
por quadro, os pontos na imagem (pixels), os pontos de mundo (metros), visibilidade e presença,
o lado de cada mão e o tempo.

    p12_mp_c <libmediapipe.so|dll> <pose|mao> <modelo.task> <cenas> <saida.json> [num]

`num` é o máximo de pessoas (pose) ou de mãos (mao); o padrão é 1 pessoa e 2 mãos.

As estruturas seguem as do pacote mediapipe 1.3.0 (mediapipe/tasks/python/vision/*_landmarker.py
e components/containers/*_c.py).

SPDX-License-Identifier: BSD-2-Clause
*/
module p12_mp_c;

import core.time : MonoTime;
import std.conv : to;
import std.file : read, write;
import std.format : format;
import std.json;
import std.math : isNaN;
import std.path : buildPath;
import std.stdio : stderr;
import std.string : fromStringz, indexOf, toStringz;

extern (C) {
    struct MpBaseOptions {
        const(char)* model_asset_buffer;
        uint model_asset_buffer_count;
        const(char)* model_asset_path;
        int file_descriptor;
        int delegate_;
        int host_environment;
        int host_system;
        const(char)* host_version;
        const(char)* ca_bundle_path;
        const(char)* app_id;
        const(char)* app_version;
        const(char)* npu_dispatch_library_dir;
        int cpu_num_threads;
        bool cpu_use_xnnpack;
        const(char)* gpu_cached_kernel_path;
        const(char)* gpu_serialized_model_dir;
        const(char)* gpu_model_token;
        int gpu_backend;
        size_t litert_runtime_handle;
        size_t litert_gpu_accelerator_handle;
        void* litert_runtime_context;
    }

    alias Retorno = void function(void*, int, const(char)*, void*, void*, long);

    struct MpPoseLandmarkerOptions {
        MpBaseOptions base_options;
        int running_mode;
        int num_poses;
        float min_pose_detection_confidence;
        float min_pose_presence_confidence;
        float min_tracking_confidence;
        bool output_segmentation_masks;
        Retorno result_callback;
        void* result_callback_user_data;
    }

    struct MpHandLandmarkerOptions {
        MpBaseOptions base_options;
        int running_mode;
        int num_hands;
        float min_hand_detection_confidence;
        float min_hand_presence_confidence;
        float min_tracking_confidence;
        Retorno result_callback;
        void* result_callback_user_data;
    }

    /// MpNormalizedLandmark e MpLandmark têm o mesmo leiaute
    struct MpLandmark {
        float x, y, z;
        bool has_visibility;
        float visibility;
        bool has_presence;
        float presence;
        const(char)* name;
    }

    struct MpLandmarks {
        MpLandmark* landmarks;
        uint landmarks_count;
    }

    struct MpCategory {
        int index;
        float score;
        const(char)* category_name;
        const(char)* display_name;
    }

    struct MpCategories {
        MpCategory* categories;
        uint categories_count;
    }

    struct MpPoseLandmarkerResult {
        void** segmentation_masks;
        uint segmentation_masks_count;
        MpLandmarks* pose_landmarks;
        uint pose_landmarks_count;
        MpLandmarks* pose_world_landmarks;
        uint pose_world_landmarks_count;
    }

    struct MpHandLandmarkerResult {
        MpCategories* handedness;
        uint handedness_count;
        MpLandmarks* hand_landmarks;
        uint hand_landmarks_count;
        MpLandmarks* hand_world_landmarks;
        uint hand_world_landmarks_count;
    }
}

__gshared {
    extern (C) int function(const MpPoseLandmarkerOptions*, void**, char**) MpPoseLandmarkerCreate;
    extern (C) int function(void*, void*, const void*, long, MpPoseLandmarkerResult*, char**) MpPoseLandmarkerDetectForVideo;
    extern (C) void function(MpPoseLandmarkerResult*) MpPoseLandmarkerCloseResult;
    extern (C) int function(void*, char**) MpPoseLandmarkerClose;
    extern (C) int function(const MpHandLandmarkerOptions*, void**, char**) MpHandLandmarkerCreate;
    extern (C) int function(void*, void*, const void*, long, MpHandLandmarkerResult*, char**) MpHandLandmarkerDetectForVideo;
    extern (C) void function(MpHandLandmarkerResult*) MpHandLandmarkerCloseResult;
    extern (C) int function(void*, char**) MpHandLandmarkerClose;
    extern (C) int function(int, int, int, const(ubyte)*, int, void**, char**) MpImageCreateFromUint8Data;
    extern (C) void function(void*) MpImageFree;
    extern (C) void function(void*) MpErrorFree;
}

version (Windows) {
    import core.sys.windows.windows;

    void* abrir(string caminho) {
        import std.utf : toUTF16z;
        // LOAD_WITH_ALTERED_SEARCH_PATH: as DLLs ao lado da libmediapipe são achadas
        return cast(void*) LoadLibraryExW(caminho.toUTF16z, null, 0x00000008);
    }

    void* simbolo(void* lib, string nome) {
        return cast(void*) GetProcAddress(cast(HMODULE) lib, nome.toStringz);
    }

    double cpuMs() {
        FILETIME a, b, k, u;
        GetProcessTimes(GetCurrentProcess(), &a, &b, &k, &u);
        ulong v(FILETIME f) {
            return (cast(ulong) f.dwHighDateTime << 32) | f.dwLowDateTime;
        }
        return (v(k) + v(u)) / 10_000.0;
    }

    struct PMC {
        DWORD cb, PageFaultCount;
        size_t PeakWorkingSetSize, WorkingSetSize, QuotaPeakPagedPoolUsage, QuotaPagedPoolUsage, QuotaPeakNonPagedPoolUsage,
            QuotaNonPagedPoolUsage, PagefileUsage, PeakPagefileUsage;
    }

    long memoria(bool pico) {
        alias F = extern (Windows) BOOL function(HANDLE, PMC*, DWORD);
        auto f = cast(F) GetProcAddress(GetModuleHandleA("kernel32"), "K32GetProcessMemoryInfo");
        PMC c;
        c.cb = PMC.sizeof;
        if (f is null || !f(GetCurrentProcess(), &c, c.cb)) return -1;
        return pico ? c.PeakWorkingSetSize : c.WorkingSetSize;
    }
} else {
    import core.sys.posix.dlfcn : RTLD_NOW, dlopen, dlsym;
    import core.sys.posix.sys.resource : RUSAGE_SELF, getrusage, rusage;

    void* abrir(string caminho) {
        return dlopen(caminho.toStringz, RTLD_NOW);
    }

    void* simbolo(void* lib, string nome) {
        return dlsym(lib, nome.toStringz);
    }

    double cpuMs() {
        rusage r;
        getrusage(RUSAGE_SELF, &r);
        return (r.ru_utime.tv_sec + r.ru_stime.tv_sec) * 1000.0 + (r.ru_utime.tv_usec + r.ru_stime.tv_usec) / 1000.0;
    }

    long memoria(bool pico) {
        import std.file : readText;
        import std.array : split;
        if (pico) {
            rusage r;
            getrusage(RUSAGE_SELF, &r);
            return cast(long) r.ru_maxrss * 1024;
        }
        return readText("/proc/self/statm").split[1].to!long * 4096;
    }
}

/// Lê um .npy uint8 de 4 dimensões (quadros, altura, largura, 3), em ordem C.
ubyte[] lerNpy(string caminho, out size_t[4] forma) {
    auto d = cast(ubyte[]) read(caminho);
    if (d.length < 10 || d[0 .. 6] != cast(ubyte[]) "\x93NUMPY") throw new Exception("npy inválido");
    size_t tam, ini;
    if (d[6] == 1) {
        tam = d[8] | (d[9] << 8);
        ini = 10;
    } else {
        tam = d[8] | (d[9] << 8) | (d[10] << 16) | (d[11] << 24);
        ini = 12;
    }
    auto cab = cast(string) d[ini .. ini + tam];
    if (cab.indexOf("'|u1'") < 0 || cab.indexOf("'fortran_order': False") < 0) throw new Exception("npy não é uint8 em ordem C");
    auto a = cab.indexOf("(") + 1, b = cab.indexOf(")");
    import std.array : split;
    import std.string : strip;
    size_t k;
    foreach (p; cab[a .. b].split(",")) {
        if (p.strip.length == 0) continue;
        forma[k++] = p.strip.to!size_t;
    }
    if (k != 4 || forma[3] != 3) throw new Exception("npy com forma inesperada");
    return d[ini + tam .. $];
}

void carregar(string caminho) {
    auto lib = abrir(caminho);
    if (lib is null) throw new Exception("não abriu " ~ caminho);
    void ligar(T)(ref T f, string nome) {
        f = cast(T) simbolo(lib, nome);
        if (f is null) throw new Exception("falta " ~ nome);
    }
    ligar(MpPoseLandmarkerCreate, "MpPoseLandmarkerCreate");
    ligar(MpPoseLandmarkerDetectForVideo, "MpPoseLandmarkerDetectForVideo");
    ligar(MpPoseLandmarkerCloseResult, "MpPoseLandmarkerCloseResult");
    ligar(MpPoseLandmarkerClose, "MpPoseLandmarkerClose");
    ligar(MpHandLandmarkerCreate, "MpHandLandmarkerCreate");
    ligar(MpHandLandmarkerDetectForVideo, "MpHandLandmarkerDetectForVideo");
    ligar(MpHandLandmarkerCloseResult, "MpHandLandmarkerCloseResult");
    ligar(MpHandLandmarkerClose, "MpHandLandmarkerClose");
    ligar(MpImageCreateFromUint8Data, "MpImageCreateFromUint8Data");
    ligar(MpImageFree, "MpImageFree");
    ligar(MpErrorFree, "MpErrorFree");
}

void conferir(int status, char* erro, string onde) {
    if (status == 0) return;
    string m = erro ? fromStringz(erro).idup : "";
    if (erro) MpErrorFree(erro);
    throw new Exception(format("%s: status %d: %s", onde, status, m));
}

double r4(double v) {
    import std.math : round;
    return round(v * 1e4) / 1e4;
}

/// Pontos na imagem em pixels, com z, visibilidade e presença (−1 quando o modelo não dá).
JSONValue pontosImagem(const MpLandmarks l, int W, int H) {
    JSONValue[] r;
    foreach (p; l.landmarks[0 .. l.landmarks_count])
        r ~= JSONValue([r4(p.x * W), r4(p.y * H), r4(p.z * W), p.has_visibility ? r4(p.visibility) : -1.0,
                        p.has_presence ? r4(p.presence) : -1.0]);
    return JSONValue(r);
}

JSONValue pontosMundo(const MpLandmarks l) {
    JSONValue[] r;
    foreach (p; l.landmarks[0 .. l.landmarks_count]) r ~= JSONValue([r4(p.x), r4(p.y), r4(p.z)]);
    return JSONValue(r);
}

int main(string[] args) {
    if (args.length < 6 || args.length > 7 || (args[2] != "pose" && args[2] != "mao")) {
        stderr.writeln("uso: p12_mp_c <libmediapipe> <pose|mao> <modelo.task> <cenas> <saida.json> [num]");
        return 2;
    }
    carregar(args[1]);
    immutable pose = args[2] == "pose";
    immutable num = args.length == 7 ? args[6].to!int : (pose ? 1 : 2);
    auto meta = parseJSON(cast(string) read(buildPath(args[4], "meta.json")));
    ubyte[] dados;
    string arqAtual;
    JSONValue[] sequencias;
    double[] criar;
    long memAntes = -1, memCom = -1;
    immutable modelo = args[3].toStringz;
    foreach (seq; meta["sequencias"].array) {
        immutable arq = seq["arquivo"].str;
        if (arq != arqAtual) {   // um arquivo por sequência: só o da vez fica na memória
            size_t[4] f;
            dados = null;
            dados = lerNpy(buildPath(args[4], arq), f);
            arqAtual = arq;
        }
        immutable H = cast(int) seq["H"].integer, W = cast(int) seq["W"].integer;
        immutable tamQuadro = cast(size_t) H * W * 3;
        if (memAntes < 0) memAntes = memoria(false);

        MpBaseOptions base;
        base.model_asset_path = modelo;
        base.delegate_ = 1;   // CPU, como o pacote Python
        version (Windows) base.host_system = 3;
        else base.host_system = 1;
        void* lm;
        char* erro;
        auto t0 = MonoTime.currTime;
        if (pose) {
            MpPoseLandmarkerOptions op;
            op.base_options = base;
            op.running_mode = 2;   // vídeo
            op.num_poses = num;
            op.min_pose_detection_confidence = 0.5;
            op.min_pose_presence_confidence = 0.5;
            op.min_tracking_confidence = 0.5;
            conferir(MpPoseLandmarkerCreate(&op, &lm, &erro), erro, "criar pose");
        } else {
            MpHandLandmarkerOptions op;
            op.base_options = base;
            op.running_mode = 2;
            op.num_hands = num;
            op.min_hand_detection_confidence = 0.5;
            op.min_hand_presence_confidence = 0.5;
            op.min_tracking_confidence = 0.5;
            conferir(MpHandLandmarkerCreate(&op, &lm, &erro), erro, "criar mão");
        }
        criar ~= (MonoTime.currTime - t0).total!"usecs" / 1000.0;

        JSONValue[] linhas;
        long ts = 0;
        immutable cpu0 = cpuMs();
        auto s0 = MonoTime.currTime;
        foreach (iv; seq["indices"].array) {
            immutable i = cast(size_t) iv.integer;
            auto quadro = dados[i * tamQuadro .. (i + 1) * tamQuadro];
            immutable c0 = cpuMs();
            auto p0 = MonoTime.currTime;
            void* img;
            conferir(MpImageCreateFromUint8Data(1, W, H, quadro.ptr, cast(int) quadro.length, &img, &erro), erro, "imagem");
            ts += 33;
            JSONValue[] achados;
            if (pose) {
                MpPoseLandmarkerResult r;
                conferir(MpPoseLandmarkerDetectForVideo(lm, img, null, ts, &r, &erro), erro, "detectar pose");
                foreach (k; 0 .. r.pose_landmarks_count) {
                    JSONValue a = JSONValue(string[string].init);
                    a["img"] = pontosImagem(r.pose_landmarks[k], W, H);
                    if (k < r.pose_world_landmarks_count) a["mundo"] = pontosMundo(r.pose_world_landmarks[k]);
                    achados ~= a;
                }
                MpPoseLandmarkerCloseResult(&r);
            } else {
                MpHandLandmarkerResult r;
                conferir(MpHandLandmarkerDetectForVideo(lm, img, null, ts, &r, &erro), erro, "detectar mão");
                foreach (k; 0 .. r.hand_landmarks_count) {
                    JSONValue a = JSONValue(string[string].init);
                    a["img"] = pontosImagem(r.hand_landmarks[k], W, H);
                    if (k < r.hand_world_landmarks_count) a["mundo"] = pontosMundo(r.hand_world_landmarks[k]);
                    if (k < r.handedness_count && r.handedness[k].categories_count > 0) {
                        auto c = r.handedness[k].categories[0];
                        a["lado"] = c.category_name ? fromStringz(c.category_name).idup : "";
                        a["lado_score"] = r4(c.score);
                    }
                    achados ~= a;
                }
                MpHandLandmarkerCloseResult(&r);
            }
            immutable ms = (MonoTime.currTime - p0).total!"usecs" / 1000.0;
            MpImageFree(img);
            linhas ~= JSONValue([JSONValue(achados), JSONValue(ms), JSONValue(cpuMs() - c0)]);
        }
        immutable cpuSeq = cpuMs() - cpu0, msSeq = (MonoTime.currTime - s0).total!"usecs" / 1000.0;
        if (memCom < 0) memCom = memoria(false);
        if (pose) conferir(MpPoseLandmarkerClose(lm, &erro), erro, "fechar pose");
        else conferir(MpHandLandmarkerClose(lm, &erro), erro, "fechar mão");
        JSONValue s = JSONValue(string[string].init);
        s["nome"] = seq["nome"].str;
        s["quadros"] = JSONValue(linhas);
        s["cpu_ms"] = cpuSeq;
        s["ms"] = msSeq;
        sequencias ~= s;
    }
    JSONValue o = JSONValue(string[string].init);
    o["tarefa"] = args[2];
    o["sequencias"] = JSONValue(sequencias);
    o["ms_criar"] = JSONValue(criar);
    JSONValue mem = JSONValue(string[string].init);
    mem["antes"] = memAntes;
    mem["com_rastreador"] = memCom;
    mem["fim"] = memoria(false);
    mem["pico"] = memoria(true);
    o["memoria"] = mem;
    write(args[5], o.toString(JSONOptions.specialFloatLiterals).replace(`"NaN"`, "null"));
    return 0;
}

private string replace(string s, string de, string para) {
    import std.array : replace;
    return s.replace(de, para);
}
