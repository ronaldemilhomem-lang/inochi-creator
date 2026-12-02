/* SPDX-License-Identifier: BSD-2-Clause
   Bounded allocation/GC observation, using the unchanged Q02 fixture.
   Not UI latency, hardware qualification, proof of no leaks or a 24h test. */
module perfil_sdk;
import inochi2d;
import serializacao : puppetDeTeste;
import quadro : relogioTeste, lerRelogioTeste;
import core.memory : GC;
import core.time : MonoTime;
import std.algorithm : sort;
import std.json;
import std.stdio : writeln;

pragma(inline, false) size_t workload() {
    auto puppet = puppetDeTeste();
    foreach (_; 0 .. 30) {
        relogioTeste += 1.0 / 60.0;
        inUpdate();
        puppet.update();
    }
    return inToJson(puppet).length;
}

double elapsedMs(MonoTime start) {
    return (MonoTime.currTime - start).total!"usecs" / 1000.0;
}

double percentile(double[] observations, uint percent) {
    auto values = observations.dup;
    sort(values);
    return values[(values.length * percent + 99) / 100 - 1];
}

int main() {
    enum batches = 30, iterations = 50;
    inSetTimingFunc(&lerRelogioTeste);
    size_t bytes;
    foreach (_; 0 .. 20) bytes += workload();
    GC.collect(); GC.minimize();
    auto baseline = GC.stats();
    double[] times, collections;
    JSONValue[] samples;
    foreach (batch; 0 .. batches) {
        auto start = MonoTime.currTime;
        foreach (_; 0 .. iterations) bytes += workload();
        auto duration = elapsedMs(start);
        times ~= duration / iterations;
        auto before = GC.stats();
        start = MonoTime.currTime;
        GC.collect();
        auto collectionMs = elapsedMs(start);
        collections ~= collectionMs;
        auto after = GC.stats();
        samples ~= JSONValue([
            "batch": JSONValue(batch), "used_before_collect": JSONValue(before.usedSize),
            "used_after_collect": JSONValue(after.usedSize), "free_after_collect": JSONValue(after.freeSize),
            "allocated_thread_bytes": JSONValue(after.allocatedInCurrentThread),
            "batch_ms": JSONValue(duration), "forced_collect_wall_ms": JSONValue(collectionMs)
        ]);
    }
    auto finalStats = GC.stats();
    auto gcProfile = GC.profileStats();
    JSONValue report = JSONValue([
        "scope": JSONValue("Q02 puppetDeTeste + 30 update ticks + serialization; uninstrumented; no UI/GPU"),
        "batches": JSONValue(batches), "iterations_per_batch": JSONValue(iterations),
        "baseline_gc_used_bytes": JSONValue(baseline.usedSize), "final_gc_used_bytes": JSONValue(finalStats.usedSize),
        "allocated_thread_delta_bytes": JSONValue(finalStats.allocatedInCurrentThread - baseline.allocatedInCurrentThread),
        "serialized_bytes": JSONValue(bytes), "samples": JSONValue(samples),
        "mean_iteration_ms_p50": JSONValue(percentile(times, 50)), "mean_iteration_ms_p95": JSONValue(percentile(times, 95)),
        "forced_collect_wall_ms_p95": JSONValue(percentile(collections, 95)),
        "gc_collections_observed": JSONValue(gcProfile.numCollections),
        "gc_max_pause_ms": JSONValue(gcProfile.maxPauseTime.total!"usecs" / 1000.0),
        "gc_profile_total_pause_ms": JSONValue(gcProfile.totalPauseTime.total!"usecs" / 1000.0),
        "interactive_latency_validated": JSONValue(false), "leak_absence_proven": JSONValue(false)
    ]);
    writeln("Q08_PROFILE=", report.toString());
    return 0;
}
