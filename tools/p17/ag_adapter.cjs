"use strict";

const fs = require("node:fs");
const { initializeCanvas, readPsd, writePsdBuffer } = require("ag-psd");

initializeCanvas(
    () => { throw new Error("Este piloto usa somente buffers RGBA."); },
    (width, height) => ({ width, height, data: new Uint8ClampedArray(width * height * 4) })
);

function imageData(width, height, rgba) {
    const data = new Uint8ClampedArray(Buffer.from(rgba, "hex"));
    if (data.length !== width * height * 4) throw new Error("Dimensões RGBA inválidas.");
    return { width, height, data };
}

const [command, input, output] = process.argv.slice(2);
if (command === "write") {
    const doc = JSON.parse(fs.readFileSync(input, "utf8"));
    const psd = {
        width: doc.width,
        height: doc.height,
        imageData: imageData(doc.width, doc.height, doc.composite),
        children: doc.layers.slice().reverse().map(layer => ({
            name: layer.name,
            left: layer.left,
            top: layer.top,
            opacity: layer.opacity / 255,
            hidden: !layer.visible,
            imageData: imageData(layer.width, layer.height, layer.rgba),
        })),
    };
    fs.writeFileSync(output, writePsdBuffer(psd, { noBackground: true }));
} else if (command === "composite") {
    const { imageData } = readPsd(fs.readFileSync(input), {
        useImageData: true, skipThumbnail: true, skipLayerImageData: true,
    });
    if (!imageData) throw new Error("PSD sem composição legível.");
    fs.writeFileSync(output, Buffer.from(imageData.data).toString("hex"));
} else if (command === "read") {
    const psd = readPsd(fs.readFileSync(input), {
        useImageData: true, skipThumbnail: true, skipCompositeImageData: true,
    });
    const layers = psd.children.slice().reverse().map(layer => {
        if (layer.children || !layer.imageData) throw new Error("Esperada camada raster plana.");
        return {
            name: layer.name,
            left: layer.left, top: layer.top,
            width: layer.imageData.width, height: layer.imageData.height,
            opacity: Math.round(255 * (layer.opacity ?? 1)),
            visible: !layer.hidden,
            rgba: Buffer.from(layer.imageData.data).toString("hex"),
        };
    });
    fs.writeFileSync(output, JSON.stringify({ width: psd.width, height: psd.height, layers }));
} else {
    throw new Error("Uso: node ag_adapter.cjs read|write|composite entrada saída");
}
