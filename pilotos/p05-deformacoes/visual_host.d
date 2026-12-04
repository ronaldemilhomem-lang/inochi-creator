// Copyright (c) 2026 InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
// Real pinned SDK renderer, parameter binding and INP memory roundtrip.
// Isolated textured Parts, not the editor UI, full artist rig, FK/IK or Session.
module p05_visual;
import inochi2d;
import visual_context;
import visual_common;
import std.algorithm : max;
import std.exception : enforce;
import std.file : readText, getSize, write, mkdirRecurse;
import std.json;
import std.math : abs;
import std.path : buildPath;
import std.stdio : stderr;
import std.conv : to;

enum maximumBytes = 4 * 1024 * 1024;

int main(string[] args) {
    string phase = "request";
    try {
        enforce(args.length == 4, "usage: p05_visual model.inx request.json output-directory");
        enforce(getSize(args[2]) <= maximumBytes, "request byte limit");
        auto request = parseJSON(readText(args[2]));
        enforce(request["protocol"].str == "P05_VISUAL_V1", "protocol version");
        auto entries = request["cases"].array;
        enforce(entries.length > 0 && entries.length <= 100, "case count limit");
        // Validate complete request before loading OpenGL or the trusted model.
        bool[string] seen;
        size_t totalSampleVertices;
        foreach (entry; entries) {
            auto id = identifier(entry["id"]);
            enforce(id !in seen, "duplicate identifier"); seen[id] = true;
            enforce(entry["uuid"].type == JSONType.uinteger || entry["uuid"].type == JSONType.integer, "uuid type");
            auto uuid = entry["uuid"].toString.to!ulong;
            enforce(uuid > 0 && uuid <= uint.max, "uuid range");
            auto a = number(entry["alpha"]);
            enforce(a >= 0 && a <= 1 && number(entry["unit"]) > 0, "blend/unit");
            auto zoom = number(entry["zoom"]);
            enforce(zoom > 0 && zoom <= 1e4, "zoom");
            point(entry["center"]);
            auto n = entry["target"].array.length;
            enforce(n >= 3 && n <= 1024 && entry["reference"].array.length == n, "vertex count limit");
            foreach (p; entry["target"].array) point(p);
            foreach (p; entry["reference"].array) point(p);
            if (auto samples = "sample_alphas" in entry.object) {
                enforce(samples.array.length > 0 && samples.array.length <= 65, "pose sample count");
                totalSampleVertices += samples.array.length * n;
                enforce(totalSampleVertices <= 32768, "pose sample vertex limit");
                foreach (value; samples.array) {
                    auto alpha = number(value);
                    enforce(alpha >= 0 && alpha <= 1, "pose sample alpha");
                }
            }
        }
        phase = "OpenGL-context";
        auto renderer = createContext();
        stderr.writeln("P05 stage=context-ready renderer=", renderer);
        stderr.flush();
        phase = "SDK-init";
        inInit(&fixedClock);
        inSetViewport(256, 256);
        inSetClearColor(0, 0, 0, 0);
        phase = "model-load";
        auto source = inLoadPuppet(args[1]);
        stderr.writeln("P05 stage=model-loaded");
        stderr.flush();
        auto sourceState = inToJson(source);
        mkdirRecurse(args[3]);
        JSONValue[] results;
        foreach (entry; entries) {
            auto id = entry["id"].str;
            phase = "case-" ~ id;
            auto uuid = entry["uuid"].toString.to!uint;
            auto original = findPart(source, uuid);
            auto mesh = original.getMesh().copy();
            auto meshState = inToJson(mesh);
            auto n = mesh.vertices.length;
            enforce(n == entry["target"].array.length && mesh.indices.length <= 12288, "source mesh shape");
            auto puppet = new Puppet();
            auto part = new Part(mesh, original.textures[], uuid, puppet.root);
            part.name = "P05-" ~ id;
            auto param = new Parameter("P05-controlled-pose", false);
            auto binding = cast(DeformationParameterBinding)param.getOrAddBinding(part, "deform");
            enforce(binding !is null, "deformation binding unavailable");
            vec2[] offsets;
            foreach (i; 0 .. n) offsets ~= point(entry["target"][i]) - mesh.vertices[i];
            binding.update(vec2u(1, 0), offsets);
            puppet.parameters ~= param;
            puppet.rescanNodes();
            puppet.populateTextureSlots();
            param.value = vec2(cast(float)number(entry["alpha"]), 0);
            JSONValue[] sampledPositions;
            if (auto samples = "sample_alphas" in entry.object) {
                auto selected = param.value;
                scope(exit) param.value = selected;
                foreach (value; samples.array) {
                    param.value = vec2(cast(float)number(value), 0);
                    puppet.update();
                    JSONValue[] vertices;
                    foreach (i, vertex; mesh.vertices) {
                        auto posed = vertex + part.deformation[i];
                        vertices ~= JSONValue([JSONValue(cast(double)posed.x), JSONValue(cast(double)posed.y)]);
                    }
                    sampledPositions ~= JSONValue(vertices);
                }
            }
            auto center = point(entry["center"]);
            auto zoom = cast(float)number(entry["zoom"]);
            capture(puppet, buildPath(args[3], id ~ "-binding.rgba"), center, zoom);
            double maximumError = 0;
            foreach (i; 0 .. n) {
                auto expected = mesh.vertices[i] + (point(entry["reference"][i]) - mesh.vertices[i]) * param.value.x;
                auto actual = mesh.vertices[i] + part.deformation[i];
                maximumError = max(maximumError, cast(double)abs(actual.x - expected.x), cast(double)abs(actual.y - expected.y));
            }
            auto referenceMesh = mesh.copy();
            foreach (i; 0 .. n)
                referenceMesh.vertices[i] += (point(entry["reference"][i]) - mesh.vertices[i]) * param.value.x;
            auto reference = new Puppet();
            new Part(referenceMesh, original.textures[], uuid, reference.root);
            reference.rescanNodes();
            reference.populateTextureSlots();
            capture(reference, buildPath(args[3], id ~ "-reference.rgba"), center, zoom);
            auto encoded = inWriteINPPuppetMemory(puppet);
            enforce(encoded.length <= 32 * 1024 * 1024, "roundtrip byte limit");
            auto reopened = inLoadINPPuppet(encoded);
            auto rePart = findPart(reopened, uuid);
            enforce(inToJson(reopened) == inToJson(puppet), "INP normalized state differs");
            enforce(inToJson(rePart.getMesh()) == meshState, "INP mesh/UV/origin/topology differs");
            enforce(inToJson(part.getMesh()) == meshState && inToJson(original.getMesh()) == meshState, "source mesh mutated");
            enforce(reopened.textureSlots.length == puppet.textureSlots.length, "INP texture count differs");
            foreach (i, tex; puppet.textureSlots)
                enforce(tex.getTextureData() == reopened.textureSlots[i].getTextureData(), "INP texture pixels differ");
            enforce(reopened.parameters.length == 1, "parameter lost");
            reopened.parameters[0].value = param.value;
            capture(reopened, buildPath(args[3], id ~ "-reopened.rgba"), center, zoom);
            auto result = JSONValue(["id":JSONValue(id), "uuid":JSONValue(uuid),
                "normalized_coordinate_error":JSONValue(maximumError / number(entry["unit"])),
                "mesh_uv_origin_indices_uuid_preserved":JSONValue(true),
                "texture_pixels_preserved":JSONValue(true), "inp_state_equal":JSONValue(true),
                "serialized_bytes":JSONValue(encoded.length)]);
            if (sampledPositions.length) result["sample_positions"] = JSONValue(sampledPositions);
            results ~= result;
        }
        enforce(inToJson(source) == sourceState, "source model mutated");
        auto result = JSONValue(["protocol":JSONValue("P05_VISUAL_RESULT_V1"),
            "renderer":JSONValue(renderer), "width":JSONValue(256), "height":JSONValue(256),
            "source_state_unchanged":JSONValue(true), "cases":JSONValue(results)]);
        write(buildPath(args[3], "host.json"), result.toPrettyString());
        stderr.writeln("P05 stage=result-written cases=", results.length);
        stderr.flush();
        return 0;
    } catch (Throwable error) {
        auto diagnostic = phase ~ ": " ~ error.msg;
        stderr.writeln(diagnostic[0 .. (diagnostic.length < 512 ? diagnostic.length : 512)]);
        return 2;
    }
}
