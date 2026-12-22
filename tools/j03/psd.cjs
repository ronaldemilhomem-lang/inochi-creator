"use strict";
/*
J03 (rascunho): grava e lê PSD com o ag-psd 34.2.6 (a candidata da P20 para gravar PSD).

  node psd.cjs gravar <spec.json> <saida.psd>
      spec = {"largura", "altura", "camadas": [{"nome", "esquerda", "topo", "largura", "altura",
              "opacidade", "oculta", "rgba": "<arquivo .rgba cru>"}]}  (de baixo para cima)
  node psd.cjs ler <arquivo.psd> <saida.json>
      saída = {"largura", "altura", "camadas": [{"nome", "esquerda", "topo", "largura", "altura",
              "opacidade", "oculta", "sha256"}]}  (de baixo para cima)
SPDX-License-Identifier: BSD-2-Clause
*/
const fs = require("node:fs");
const crypto = require("node:crypto");
const { initializeCanvas, writePsdBuffer, readPsd } = require("ag-psd");

initializeCanvas(
    () => { throw new Error("só buffers RGBA"); },
    (width, height) => ({ width, height, data: new Uint8ClampedArray(width * height * 4) })
);

const [modo, entrada, saida] = process.argv.slice(2);
if (modo === "gravar") {
    const spec = JSON.parse(fs.readFileSync(entrada, "utf8"));
    const children = spec.camadas.map((c) => {
        const buf = fs.readFileSync(c.rgba);
        if (buf.length !== c.largura * c.altura * 4) throw new Error(`pixels de ${c.nome}: ${buf.length} bytes`);
        return {
            name: c.nome, left: c.esquerda, top: c.topo, opacity: c.opacidade, hidden: !!c.oculta,
            imageData: { width: c.largura, height: c.altura, data: new Uint8ClampedArray(buf) },
        };
    });
    const psd = { width: spec.largura, height: spec.altura, children };
    fs.writeFileSync(saida, writePsdBuffer(psd, { generateThumbnail: false, noBackground: true }));
} else if (modo === "ler") {
    const psd = readPsd(fs.readFileSync(entrada), { useImageData: true, skipCompositeImageData: true,
                                                     skipThumbnail: true });
    const out = { largura: psd.width, altura: psd.height, camadas: [] };
    const andar = (lista) => {
        for (const c of lista || []) {
            if (c.children) { andar(c.children); continue; }
            const d = c.imageData;
            out.camadas.push({
                nome: c.name, esquerda: c.left || 0, topo: c.top || 0,
                largura: d ? d.width : 0, altura: d ? d.height : 0,
                opacidade: c.opacity === undefined ? 1 : c.opacity, oculta: !!c.hidden,
                sha256: d ? crypto.createHash("sha256").update(Buffer.from(d.data.buffer, d.data.byteOffset, d.data.byteLength)).digest("hex") : null,
            });
        }
    };
    andar(psd.children);
    fs.writeFileSync(saida, JSON.stringify(out));
} else {
    console.error("uso: node psd.cjs gravar|ler ...");
    process.exit(2);
}
