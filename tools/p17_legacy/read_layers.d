// SPDX-License-Identifier: BSD-2-Clause
// Invoke only on the regenerated, checked compatibility copy.
module read_layers;
import psd;
import std.digest.sha : sha256Of;
import std.digest : toHexString;
import std.json;
import std.stdio;
import std.exception : enforce;

void main(string[] args) {
    enforce(args.length == 2);
    auto doc = parseDocument(args[1]);
    JSONValue[] layers;
    foreach_reverse (ref layer; doc.layers) {
        enforce(layer.type == LayerType.Any && layer.channels.length == 4);
        enforce(!layer.layerMask.length && !layer.vectorMask.length);
        uint seen;
        foreach (channel; layer.channels) {
            enforce(channel.type >= -1 && channel.type <= 2);
            seen |= 1u << (channel.type + 1);
        }
        enforce(seen == 15);
        layer.extractLayerImage();
        JSONValue item;
        item["name"] = layer.name;
        item["left"] = layer.left;
        item["top"] = layer.top;
        item["width"] = cast(long)layer.width;
        item["height"] = cast(long)layer.height;
        item["opacity"] = cast(int)layer.opacity;
        item["visible"] = (layer.flags & LayerFlags.Visible) == 0;
        item["sha256"] = toHexString(sha256Of(layer.data)).idup;
        layers ~= item;
    }
    JSONValue result;
    result["width"] = doc.width;
    result["height"] = doc.height;
    result["layers"] = layers;
    writeln(result.toString);
}
