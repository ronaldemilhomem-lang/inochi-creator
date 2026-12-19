/// G03: valores de referência do protótipo de curvas da P08 (tools/p08/ivt_curvas.d) para a
/// conferência do modelo em Python (tools/g03_curvas.py). Monta as mesmas curvas que
/// `g03_curvas.gerador` (LCG de 64 bits) e imprime JSON.
/// Compilar: ldc2 -O -Itools/p07 -Itools/p08 tools/g03/p08_ref.d tools/p08/ivt_curvas.d tools/p07/ivt_sequenciador.d
/// SPDX-License-Identifier: BSD-2-Clause
module p08_ref;

import std.stdio : write, writef;
import ivt_curvas;

ulong estado;

double rnd() {
    estado = estado * 6364136223846793005UL + 1442695040888963407UL;
    return (estado >> 11) / cast(double)(1UL << 53);
}

void main() {
    write(`{"origem": "tools/g03/p08_ref.d sobre tools/p08/ivt_curvas.d", "valores": {`);
    foreach (si, semente; [1UL, 2UL, 3UL]) {
        estado = semente;
        writef(`%s"%d": [`, si ? ", " : "", semente);
        foreach (ci; 0 .. 12) {
            immutable n = 2 + cast(int)(rnd() * 8);
            long t = 0;
            Curva c;
            foreach (_; 0 .. n) {
                t += 1 + cast(long)(rnd() * 40) * 11_760_000;
                ChaveCurva k;
                k.tique = t;
                k.valor = rnd() * 2 - 1;
                k.interp = cast(Interp) cast(int)(rnd() * 3);
                k.modo = cast(ModoAlca) cast(int)(rnd() * 2);
                c.chaves ~= k;
            }
            recalcularAuto(c);
            foreach (ref k; c.chaves) {
                if (rnd() < 0.3) {
                    k.modo = ModoAlca.livre;
                    immutable sdt = rnd() * 20_000_000, sdv = rnd() * 2 - 1;
                    immutable edt = -rnd() * 20_000_000, edv = rnd() * 2 - 1;
                    k.saida = Alca(sdt, sdv);
                    k.entrada = Alca(edt, edv);
                }
            }
            write(ci ? ", [" : "[");
            immutable double t0 = c.chaves[0].tique, t1 = c.chaves[$ - 1].tique;
            foreach (j; 0 .. 41) {
                immutable double tt = t0 - 5 + (t1 - t0 + 10) * j / 40.0;
                writef("%s%.17g", j ? ", " : "", avaliar(c, tt));
            }
            write("]");
        }
        write("]");
    }
    write("}}\n");
}
