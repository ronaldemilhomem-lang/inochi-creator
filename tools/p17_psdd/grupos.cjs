"use strict";
/*
P17 (parte do Claude): grava com o ag-psd 34.2.6 um PSD com o que o piloto do Codex deixou de
fora (grupos, grupo oculto, grupo com mistura, modos de mistura que o editor conhece e um que
não conhece, máscara de camada) e o resultado esperado da montagem, para o psdd_ler conferir.

Uso: node grupos.cjs <saida.psd> <esperado.json>  (grava também <saida>-sem-mascara.psd)
SPDX-License-Identifier: BSD-2-Clause
*/
const fs = require("node:fs");
const { initializeCanvas, writePsdBuffer } = require("ag-psd");

initializeCanvas(
    () => { throw new Error("só buffers RGBA"); },
    (width, height) => ({ width, height, data: new Uint8ClampedArray(width * height * 4) })
);

function pixels(width, height, seed) {
    const data = new Uint8ClampedArray(width * height * 4);
    for (let i = 0; i < width * height; i++) {
        data.set([(seed + i * 7) % 256, (seed * 3 + i) % 256, (seed + 91) % 256, 255], i * 4);
    }
    return { width, height, data };
}

function camada(name, left, top, seed, extra = {}) {
    return { name, left, top, imageData: pixels(6, 5, seed), ...extra };
}

// Ordem do ag-psd: de baixo para cima.
const psd = {
    width: 40, height: 30,
    children: [
        camada("fundo", 0, 0, 1, {
            mask: { left: 1, top: 1, right: 4, bottom: 4, defaultColor: 0, imageData: pixels(3, 3, 9) },
        }),
        { name: "Sombra", blendMode: "multiply", opened: true, children: [camada("sombra", 2, 2, 20)] },
        { name: "Cabeça", opened: true, children: [
            camada("olho", 10, 10, 30, { blendMode: "multiply" }),
            { name: "Boca", hidden: true, opened: false, children: [camada("lábio", 12, 14, 40)] },
            camada("luz", 8, 8, 50, { blendMode: "screen" }),
        ] },
        camada("brilho", 20, 5, 60, { blendMode: "hue" }),
    ],
};
fs.writeFileSync(process.argv[2], writePsdBuffer(psd, { noBackground: true }));
// Controle: o mesmo documento sem a máscara, para separar a queda da máscara de qualquer outra causa.
delete psd.children[0].mask;
fs.writeFileSync(process.argv[2].replace(/\.psd$/, "-sem-mascara.psd"), writePsdBuffer(psd, { noBackground: true }));

// Esperado, da frente para trás, como o editor percorre.
const esperado = [
    { caminho: "/brilho", grupo: false, mistura_psd: "hue", visivel_no_psd: true },
    { caminho: "/Cabeça", grupo: true, mistura_psd: "normal", visivel_no_psd: true },
    { caminho: "/Cabeça/luz", grupo: false, mistura_psd: "screen", visivel_no_psd: true },
    { caminho: "/Cabeça/Boca", grupo: true, mistura_psd: "normal", visivel_no_psd: false },
    { caminho: "/Cabeça/Boca/lábio", grupo: false, mistura_psd: "normal", visivel_no_psd: false },
    { caminho: "/Cabeça/olho", grupo: false, mistura_psd: "multiply", visivel_no_psd: true },
    { caminho: "/Sombra", grupo: true, mistura_psd: "multiply", visivel_no_psd: true },
    { caminho: "/Sombra/sombra", grupo: false, mistura_psd: "normal", visivel_no_psd: true },
    { caminho: "/fundo", grupo: false, mistura_psd: "normal", visivel_no_psd: true, mascara: true },
];
fs.writeFileSync(process.argv[3], JSON.stringify(esperado, null, 1));
