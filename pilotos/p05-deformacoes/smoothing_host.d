// Copyright (c) 2026 InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
// Test-only preview/cancel transaction in the pinned SDK. No smoothing solver.
module p05_smoothing;
import inochi2d;
import visual_common;
import visual_context;
import std.algorithm : max;
import std.conv : to;
import std.exception : enforce;
import std.file : getSize, read, readText, write, mkdirRecurse;
import std.json;
import std.math : abs;
import std.path : buildPath;
import std.stdio : stderr;

enum maximumBytes = 4 * 1024 * 1024;
class PreviewCancelled : Exception { this() { super("controlled preview cancellation"); } }

JSONValue coordinates(Part part, bool rest = false) {
    JSONValue[] points;
    foreach (i, v; part.getMesh().vertices) {
        auto p = rest ? v : v + part.deformation[i];
        points ~= JSONValue([JSONValue(cast(double)p.x), JSONValue(cast(double)p.y)]);
    }
    return JSONValue(points);
}

vec2[] offsetsFor(JSONValue positions, ref MeshData mesh) {
    enforce(positions.array.length == mesh.vertices.length, "mesh vertex count differs");
    vec2[] result;
    foreach (i, p; positions.array) result ~= point(p) - mesh.vertices[i];
    return result;
}
double coordinateError(Part part, JSONValue positions, double unitSize) {
    double result = 0;
    foreach (i, expected; positions.array) {
        auto actual = part.getMesh().vertices[i] + part.deformation[i];
        auto wanted = point(expected);
        result = max(result, cast(double)abs(actual.x-wanted.x), cast(double)abs(actual.y-wanted.y));
    }
    return result / unitSize;
}
Puppet reference(Part original, JSONValue positions) {
    auto mesh = original.getMesh().copy();
    foreach (i; 0 .. mesh.vertices.length) mesh.vertices[i] = point(positions[i]);
    auto puppet = new Puppet();
    new Part(mesh, original.textures[], original.uuid, puppet.root);
    puppet.rescanNodes();
    puppet.populateTextureSlots();
    return puppet;
}
Puppet reload(Puppet source, uint uuid, string meshState) {
    // fmt/package.d writes p.meta.version_ = IN_VERSION. Serialize a preview
    // without leaving that side effect on the caller's cancelled test state.
    auto sourceVersion = source.meta.version_;
    scope(exit) source.meta.version_ = sourceVersion;
    auto encoded = inWriteINPPuppetMemory(source);
    enforce(encoded.length <= 32 * 1024 * 1024, "INP byte limit");
    auto result = inLoadINPPuppet(encoded);
    enforce(inToJson(result) == inToJson(source), "INP state differs");
    enforce(inToJson(findPart(result, uuid).getMesh()) == meshState, "INP mesh/UV/origin/topology differs");
    enforce(result.textureSlots.length == source.textureSlots.length, "INP texture count differs");
    foreach (i, tex; source.textureSlots)
        enforce(tex.getTextureData() == result.textureSlots[i].getTextureData(), "INP texture pixels differ");
    enforce(result.parameters.length == 1, "INP parameter lost");
    result.parameters[0].value = source.parameters[0].value;
    return result;
}

int main(string[] args) {
    string phase = "request";
    try {
        enforce(args.length == 4, "usage: p05_smoothing model.inx request.json output-directory");
        enforce(getSize(args[2]) <= maximumBytes, "request byte limit");
        auto request = parseJSON(readText(args[2]));
        enforce(request["protocol"].str == "P05_SMOOTHING_V1", "protocol version");
        auto entries = request["cases"].array;
        enforce(entries.length > 0 && entries.length <= 100, "case count limit");
        bool[string] seen;
        foreach (entry; entries) {
            auto id = identifier(entry["id"]);
            enforce(id !in seen, "duplicate identifier"); seen[id] = true;
            enforce(entry["uuid"].type == JSONType.integer || entry["uuid"].type == JSONType.uinteger, "uuid type");
            auto uuid = entry["uuid"].toString.to!ulong;
            enforce(uuid > 0 && uuid <= uint.max, "uuid range");
            enforce(number(entry["unit"]) > 0, "unit");
            enforce(number(entry["zoom"]) > 0 && number(entry["zoom"]) <= 1e4, "zoom");
            point(entry["center"]);
            auto n = entry["before"].array.length;
            enforce(n >= 3 && n <= 1024 && entry["proposal"].array.length == n, "vertex count limit");
            foreach (p; entry["before"].array) point(p);
            foreach (p; entry["proposal"].array) point(p);
            auto validatedCancellation = entry["cancel_after_preview"].boolean; // No numeric coercion.
        }
        phase = "OpenGL-context";
        auto renderer = createContext(); // Process owns GL through SDK GC finalization.
        inInit(&fixedClock);
        inSetViewport(256, 256);
        inSetClearColor(0, 0, 0, 0);
        phase = "model-load";
        auto source = inLoadPuppet(args[1]);
        auto sourceState = inToJson(source);
        mkdirRecurse(args[3]);
        JSONValue[] results;
        foreach (entry; entries) {
            auto id = entry["id"].str;
            phase = "preview-" ~ id;
            auto uuid = entry["uuid"].toString.to!uint;
            auto original = findPart(source, uuid);
            auto mesh = original.getMesh().copy();
            auto meshState = inToJson(mesh);
            enforce(mesh.vertices.length == entry["before"].array.length && mesh.indices.length <= 12288, "source mesh shape");
            auto puppet = new Puppet();
            auto part = new Part(mesh, original.textures[], uuid, puppet.root);
            part.name = "P05-preview-" ~ id;
            auto param = new Parameter("P05-preview-cancel", false);
            auto binding = cast(DeformationParameterBinding)param.getOrAddBinding(part, "deform");
            enforce(binding !is null, "deformation binding unavailable");
            auto baselineOffsets = offsetsFor(entry["before"], mesh);
            binding.update(vec2u(1, 0), baselineOffsets);
            param.value = vec2(1, 0); // C++ already evaluated half/full pose exactly once.
            puppet.parameters ~= param;
            puppet.rescanNodes();
            puppet.populateTextureSlots();
            auto center = point(entry["center"]);
            auto zoom = cast(float)number(entry["zoom"]);
            auto unitSize = number(entry["unit"]);
            string output(string kind) { return buildPath(args[3], id ~ "-" ~ kind ~ ".rgba"); }
            capture(puppet, output("before"), center, zoom);
            auto baselineState = inToJson(puppet);
            auto baselineValue = param.value;
            auto beforeError = coordinateError(part, entry["before"], unitSize);
            auto beforeCoordinates = coordinates(part);
            auto restCoordinates = coordinates(part, true);
            capture(reference(original, entry["before"]), output("before-reference"), center, zoom);
            double previewError = 0;
            JSONValue previewCoordinates;
            bool cancelled = false;
            {
                // Runs for normal cancellation and for every exception path.
                scope(exit) {
                    binding.update(vec2u(1, 0), baselineOffsets);
                    param.value = baselineValue;
                }
                try {
                    binding.update(vec2u(1, 0), offsetsFor(entry["proposal"], mesh));
                    capture(puppet, output("preview"), center, zoom);
                    previewError = coordinateError(part, entry["proposal"], unitSize);
                    previewCoordinates = coordinates(part);
                    capture(reference(original, entry["proposal"]), output("preview-reference"), center, zoom);
                    if (entry["cancel_after_preview"].boolean) throw new PreviewCancelled();
                    auto previewReload = reload(puppet, uuid, meshState);
                    capture(previewReload, output("preview-reloaded"), center, zoom);
                } catch (PreviewCancelled error) {
                    cancelled = true; // Only the deliberately injected control is caught.
                }
            }
            // All experiments cancel the preview, even an acceptable control.
            capture(puppet, output("rollback"), center, zoom);
            auto rollbackError = coordinateError(part, entry["before"], unitSize);
            enforce(inToJson(puppet) == baselineState && param.value == baselineValue, "rollback changed binding/parameter state");
            enforce(read(output("before")) == read(output("rollback")), "rollback pixels differ");
            auto rollbackReload = reload(puppet, uuid, meshState);
            capture(rollbackReload, output("rollback-reloaded"), center, zoom);
            enforce(inToJson(puppet) == baselineState && param.value == baselineValue, "rollback serialization mutated original state");
            enforce(read(output("before")) == read(output("rollback-reloaded")), "reloaded rollback pixels differ");
            enforce(inToJson(part.getMesh()) == meshState && inToJson(original.getMesh()) == meshState, "source mesh mutated");
            results ~= JSONValue(["id":JSONValue(id), "uuid":JSONValue(uuid),
                "before_coordinate_error":JSONValue(beforeError), "preview_coordinate_error":JSONValue(previewError),
                "rollback_coordinate_error":JSONValue(rollbackError), "state_restored":JSONValue(true),
                "rollback_pixels_identical":JSONValue(true), "rollback_reload_pixels_identical":JSONValue(true),
                "preview_inp_exercised":JSONValue(!cancelled), "preview_cancelled_by_control":JSONValue(cancelled),
                "rollback_inp_equal":JSONValue(true),
                "source_meta_version":JSONValue(puppet.meta.version_),
                "serialized_meta_version":JSONValue(rollbackReload.meta.version_),
                "rest_vertices":restCoordinates, "before_vertices":beforeCoordinates, "preview_vertices":previewCoordinates,
                "mesh_uv_origin_indices_uuid_preserved":JSONValue(true), "texture_pixels_preserved":JSONValue(true),
                "final_state":JSONValue("original_pose_after_preview_cancel")]);
        }
        enforce(inToJson(source) == sourceState, "source model mutated");
        write(buildPath(args[3], "host.json"), JSONValue(["protocol":JSONValue("P05_SMOOTHING_RESULT_V1"),
            "renderer":JSONValue(renderer), "width":JSONValue(256), "height":JSONValue(256),
            "source_state_unchanged":JSONValue(true), "cases":JSONValue(results)]).toPrettyString());
        stderr.writeln("P05 smoothing stage=result-written cases=", results.length);
        stderr.flush();
        return 0;
    } catch (Throwable error) {
        auto diagnostic = phase ~ ": " ~ error.msg;
        stderr.writeln(diagnostic[0 .. (diagnostic.length < 512 ? diagnostic.length : 512)]);
        return 2;
    }
}
