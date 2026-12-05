/* Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause */
module creator.panels.referencia3d;

import bindbc.imgui;
import creator.panels;
import creator.referencia3d.gpu;
import creator.referencia3d.modelo;
import creator.widgets : incText;
import i18n;
import std.algorithm : min;

final class Reference3DPanel : Panel {
    private ReferencePose pose;
    private ReferenceProjection projection;
    private ReferenceRenderer renderer;
    private bool failed;

    this() {
        super("Reference3D", "3D Reference", false);
    }

protected:
    override void onBeginUpdate() {
        igSetNextWindowSize(ImVec2(370, 480), ImGuiCond.FirstUseEver);
        super.onBeginUpdate();
    }

    override void onUpdate() {
        if (!referenceContextSupported()) {
            incText(_("3D Reference requires OpenGL 3.2."));
            return;
        }
        if (failed) {
            incText(_("Could not render the 3D reference."));
            if (igButton(__("Retry"))) failed = false;
            return;
        }
        igSliderFloat(__("Yaw (Y)"), &pose.yaw, -180, 180, "%.0f°", ImGuiSliderFlags.AlwaysClamp);
        igSliderFloat(__("Pitch (X)"), &pose.pitch, -89, 89, "%.0f°", ImGuiSliderFlags.AlwaysClamp);
        igSliderFloat(__("Roll (Z)"), &pose.roll, -180, 180, "%.0f°", ImGuiSliderFlags.AlwaysClamp);
        bool perspective = projection == ReferenceProjection.perspective;
        if (igCheckbox(__("Perspective"), &perspective))
            projection = perspective ? ReferenceProjection.perspective : ReferenceProjection.orthographic;
        igSameLine();
        if (igButton(__("Reset Pose"))) pose = ReferencePose();

        ImVec2 available;
        igGetContentRegionAvail(&available);
        if (available.x < 32 || available.y < 32) return;
        const width = cast(int) min(available.x, 1024);
        const height = cast(int) min(available.y, 1024);
        try {
            if (renderer is null) renderer = new ReferenceRenderer();
            auto texture = renderer.render(pose, projection, width, height);
            igImage(cast(void*) cast(size_t) texture, ImVec2(width, height), ImVec2(0, 1), ImVec2(1, 0));
        } catch (Exception) {
            onFinalize();
            failed = true;
        }
    }

    override void onFinalize() {
        if (renderer) renderer.close();
        renderer = null;
    }
}

mixin incPanel!Reference3DPanel;
