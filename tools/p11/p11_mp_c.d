/**
P11: MediaPipe Face Landmarker chamado direto do D pela API C (`libmediapipe`, a mesma biblioteca
que o pacote Python carrega por ctypes), sem Python. Lê as cenas de tools/p11_rastreamento.py e
grava o mesmo JSON de tools/p11/rodar_rastreador.py, para a mesma avaliação.

    p11_mp_c <libmediapipe.so|dll> <face_landmarker.task> <cenas> <saida.json>

As estruturas seguem as do pacote mediapipe 1.3.0 (mediapipe/tasks/python/.../*_c.py): opções
base, opções do Face Landmarker, imagem, resultado (marcos normalizados, blendshapes e matrizes
em ordem de coluna).

SPDX-License-Identifier: BSD-2-Clause
*/
module p11_mp_c;

import core.time : MonoTime;
import std.conv : to;
import std.file : read, write;
import std.format : format;
import std.json;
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

    struct MpFaceLandmarkerOptions {
        MpBaseOptions base_options;
        int running_mode;
        int num_faces;
        float min_face_detection_confidence;
        float min_face_presence_confidence;
        float min_tracking_confidence;
        bool output_face_blendshapes;
        bool output_facial_transformation_matrixes;
        Retorno result_callback;
        void* result_callback_user_data;
    }

    struct MpNormalizedLandmark {
        float x, y, z;
        bool has_visibility;
        float visibility;
        bool has_presence;
        float presence;
        const(char)* name;
    }

    struct MpNormalizedLandmarks {
        MpNormalizedLandmark* landmarks;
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

    struct MpMatrix {
        uint rows, cols;
        float* data;
    }

    struct MpFaceLandmarkerResult {
        MpNormalizedLandmarks* face_landmarks;
        uint face_landmarks_count;
        MpCategories* face_blendshapes;
        uint face_blendshapes_count;
        MpMatrix* facial_transformation_matrixes;
        uint facial_transformation_matrixes_count;
    }
}

__gshared {
    extern (C) int function(const MpFaceLandmarkerOptions*, void**, char**) MpFaceLandmarkerCreate;
    extern (C) int function(void*, void*, const void*, long, MpFaceLandmarkerResult*, char**) MpFaceLandmarkerDetectForVideo;
    extern (C) void function(MpFaceLandmarkerResult*) MpFaceLandmarkerCloseResult;
    extern (C) int function(void*, char**) MpFaceLandmarkerClose;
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

void carregar(string caminho) {
    auto lib = abrir(caminho);
    if (lib is null) throw new Exception("não abriu " ~ caminho);
    void ligar(T)(ref T f, string nome) {
        f = cast(T) simbolo(lib, nome);
        if (f is null) throw new Exception("falta " ~ nome);
    }
    ligar(MpFaceLandmarkerCreate, "MpFaceLandmarkerCreate");
    ligar(MpFaceLandmarkerDetectForVideo, "MpFaceLandmarkerDetectForVideo");
    ligar(MpFaceLandmarkerCloseResult, "MpFaceLandmarkerCloseResult");
    ligar(MpFaceLandmarkerClose, "MpFaceLandmarkerClose");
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

int main(string[] args) {
    if (args.length != 5) {
        stderr.writeln("uso: p11_mp_c <libmediapipe> <face_landmarker.task> <cenas> <saida.json>");
        return 2;
    }
    carregar(args[1]);
    auto meta = parseJSON(cast(string) read(buildPath(args[3], "meta.json")));
    ubyte[][string] arquivos;
    size_t[4][string] formas;
    JSONValue[] sequencias;
    double[] criar;
    long memAntes = -1, memCom = -1;
    immutable modelo = args[2].toStringz;
    foreach (seq; meta["sequencias"].array) {
        immutable arq = seq["arquivo"].str;
        if (arq !in arquivos) {
            size_t[4] f;
            arquivos[arq] = lerNpy(buildPath(args[3], arq), f);
            formas[arq] = f;
        }
        auto dados = arquivos[arq];
        immutable H = cast(int) seq["H"].integer, W = cast(int) seq["W"].integer;
        immutable tamQuadro = cast(size_t) H * W * 3;
        if (memAntes < 0) memAntes = memoria(false);

        MpFaceLandmarkerOptions op;
        op.base_options.model_asset_path = modelo;
        op.base_options.delegate_ = 1;   // CPU, como o pacote Python
        version (Windows) op.base_options.host_system = 3;
        else op.base_options.host_system = 1;
        op.running_mode = 2;             // vídeo
        op.num_faces = 1;
        op.min_face_detection_confidence = 0.5;
        op.min_face_presence_confidence = 0.5;
        op.min_tracking_confidence = 0.5;
        op.output_face_blendshapes = true;
        op.output_facial_transformation_matrixes = true;
        void* lm;
        char* erro;
        auto t0 = MonoTime.currTime;
        conferir(MpFaceLandmarkerCreate(&op, &lm, &erro), erro, "criar");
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
            MpFaceLandmarkerResult r;
            conferir(MpFaceLandmarkerDetectForVideo(lm, img, null, ts, &r, &erro), erro, "detectar");
            JSONValue linha;
            if (r.face_landmarks_count > 0 && r.facial_transformation_matrixes_count > 0
                    && r.face_landmarks[0].landmarks_count > 1) {
                auto M = r.facial_transformation_matrixes[0];
                double[9] R;
                foreach (lin; 0 .. 3)
                    foreach (col; 0 .. 3) R[lin * 3 + col] = M.data[col * M.rows + lin];   // ordem de coluna
                auto nariz = r.face_landmarks[0].landmarks[1];
                double[string] bs;
                if (r.face_blendshapes_count > 0)
                    foreach (c; r.face_blendshapes[0].categories[0 .. r.face_blendshapes[0].categories_count])
                        bs[fromStringz(c.category_name).idup] = c.score;
                immutable ms = (MonoTime.currTime - p0).total!"usecs" / 1000.0;
                JSONValue ex = JSONValue(string[string].init);
                ex["olho_e"] = bs.get("eyeBlinkLeft", double.nan);
                ex["olho_d"] = bs.get("eyeBlinkRight", double.nan);
                ex["boca_abre"] = bs.get("jawOpen", double.nan);
                linha = JSONValue([JSONValue(1), JSONValue(R[]), JSONValue([nariz.x * W, nariz.y * H]), JSONValue(ms),
                                   JSONValue(cpuMs() - c0), ex]);
            } else {
                immutable ms = (MonoTime.currTime - p0).total!"usecs" / 1000.0;
                linha = JSONValue([JSONValue(0), JSONValue(null), JSONValue(null), JSONValue(ms), JSONValue(cpuMs() - c0),
                                   JSONValue(null)]);
            }
            MpFaceLandmarkerCloseResult(&r);
            MpImageFree(img);
            linhas ~= linha;
        }
        immutable cpuSeq = cpuMs() - cpu0, msSeq = (MonoTime.currTime - s0).total!"usecs" / 1000.0;
        if (memCom < 0) memCom = memoria(false);
        conferir(MpFaceLandmarkerClose(lm, &erro), erro, "fechar");
        JSONValue s = JSONValue(string[string].init);
        s["nome"] = seq["nome"].str;
        s["quadros"] = JSONValue(linhas);
        s["cpu_ms"] = cpuSeq;
        s["ms"] = msSeq;
        sequencias ~= s;
    }
    JSONValue o = JSONValue(string[string].init);
    o["rastreador"] = "mediapipe_c_d";
    o["sequencias"] = JSONValue(sequencias);
    o["ms_criar"] = JSONValue(criar);
    JSONValue mem = JSONValue(string[string].init);
    mem["antes"] = memAntes;
    mem["com_rastreador"] = memCom;
    mem["fim"] = memoria(false);
    mem["pico"] = memoria(true);
    o["memoria"] = mem;
    // NaN não é JSON: vira null
    write(args[4], o.toString(JSONOptions.specialFloatLiterals).replace(`"NaN"`, "null"));
    return 0;
}

private string replace(string s, string de, string para) {
    import std.array : replace;
    return s.replace(de, para);
}
