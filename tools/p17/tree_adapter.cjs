"use strict";
// P17: isolated RGBA8 tree adapter. The Python caller validates the manifest.
const fs = require("node:fs");
const { initializeCanvas, readPsd, writePsdBuffer } = require("ag-psd");
initializeCanvas(
    () => { throw new Error("Somente buffers RGBA no piloto."); },
    (width, height) => ({width, height, data:new Uint8ClampedArray(width*height*4)})
);
function imageData(layer) {
    const data = new Uint8ClampedArray(Buffer.from(layer.rgba, "hex"));
    if (data.length !== layer.width * layer.height * 4) throw new Error("Buffer RGBA inválido");
    return {width:layer.width,height:layer.height,data};
}
function encode(layer) {
    const common = {name:layer.name, hidden:!layer.visible,
        opacity:layer.opacity/255, blendMode:layer.blend};
    if (layer.children) return {...common,children:layer.children.map(encode)};
    const result = {...common,left:layer.left,top:layer.top,imageData:imageData(layer)};
    if (layer.mask) {
        const m=layer.mask;
        result.mask={left:m.left,top:m.top,right:m.right,bottom:m.bottom,
            defaultColor:m.defaultColor,imageData:imageData(m)};
    }
    return result;
}
function snapshot(layer) {
    const common = {name:layer.name, visible:!layer.hidden,
        opacity:Math.round((layer.opacity ?? 1)*255), blend:layer.blendMode ?? "normal"};
    if (layer.children) return {...common,children:layer.children.map(snapshot)};
    const im=layer.imageData;
    if (!im) throw new Error("Camada raster sem RGBA");
    const result={...common,left:layer.left,top:layer.top,width:im.width,height:im.height,
        rgba:Buffer.from(im.data).toString("hex")};
    if (layer.mask) {
        const m=layer.mask;
        if (!m.imageData) throw new Error("Máscara sem imagem");
        result.mask={left:m.left,top:m.top,right:m.right,bottom:m.bottom,
            defaultColor:m.defaultColor ?? 0,width:m.imageData.width,height:m.imageData.height,
            rgba:Buffer.from(m.imageData.data).toString("hex")};
    }
    return result;
}
const [cmd,input,output]=process.argv.slice(2);
if (cmd === "write") {
    const d=JSON.parse(fs.readFileSync(input,"utf8"));
    const psd={width:d.width,height:d.height,
        imageData:imageData({width:d.width,height:d.height,rgba:d.composite}),
        children:d.layers.map(encode)};
    fs.writeFileSync(output,writePsdBuffer(psd,{noBackground:true}));
} else if (cmd === "read") {
    const p=readPsd(fs.readFileSync(input),{useImageData:true,skipThumbnail:true});
    if (!p.imageData) throw new Error("PSD sem imagem composta");
    fs.writeFileSync(output,JSON.stringify({width:p.width,height:p.height,
        layers:p.children.map(snapshot),composite:Buffer.from(p.imageData.data).toString("hex")}));
} else throw new Error("Uso: node tree_adapter.cjs write|read entrada saída");
