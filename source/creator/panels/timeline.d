/*
    Copyright © 2020-2023, Inochi2D Project
    Distributed under the 2-Clause BSD License, see LICENSE file.
    
    Authors: Luna Nielsen
*/
module creator.panels.timeline;
import creator.panels;
import i18n;
import inochi2d;
import bindbc.imgui;
import creator.widgets;
import creator;
import inmath.noise;
import creator.ext.param;
import creator.ext;
import creator.actions : Action;
import creator.animation.curveedit;
import creator.animation.timelineedit;
import creator.core.actionstack : incActionPush;
import creator.core.tasks : incSetStatus;
import creator.widgets.curvegraph;
import inochi2d.core.animation.player;
import std.conv;

private {
    float tlWidth_ = DEF_HEADER_WIDTH;
    float[] tlTrackHeights_;
}

void incAnimationTimelineUpdate(ref Animation anim) {
    tlTrackHeights_.length = anim.lanes.length;
    foreach(i, track; anim.lanes) {
        tlTrackHeights_[i] = MIN_TRACK_HEIGHT;
    }
}

float incAnimationGetTimelineWidth() {
    return tlWidth_;
}

float[] incAnimationGetTrackHeights() {
    return tlTrackHeights_;
}

private class TimelineEditAction(Change) : Action {
    Puppet puppet;
    string animationName;
    Change change;
    string description, undoDescription;

    this(Puppet puppet, string animationName, Change change, string description, string undoDescription) {
        this.puppet = puppet;
        this.animationName = animationName;
        this.change = change;
        this.description = description;
        this.undoDescription = undoDescription;
    }

    private void apply(bool forward) {
        if (auto animation = animationName in puppet.getAnimations()) {
            if (change.apply(*animation, forward)) {
                if (incActivePuppet() is puppet && incAnimationGet() && incAnimationGet().name == animationName)
                    incAnimationRender();
                return;
            }
        }
        incSetStatus(_("The animation changed. The keyframe edit could not be replayed."));
    }

    override void rollback() { apply(false); }
    override void redo() { apply(true); }
    override string describe() { return _(description); }
    override string describeUndo() { return _(undoDescription); }
    override string getName() { return describe(); }
    override bool merge(Action other) { return false; }
    override bool canMerge(Action other) { return false; }
}

/**
    The timeline panel
*/
class TimelinePanel : Panel {
private:
    float scroll = 0;
    float hscroll = 0;
    float zoom = 1;
    float widgetHeight;
    AnimationPlaybackRef selectionAnimation;
    TimelineKey[] selection;
    AnimationPlaybackRef curveAnimation;
    CurveEdit curve;
    int draggedCurveHandle;

    void nudgeSelection(AnimationPlaybackRef playback, int direction) {
        if (!playback) return;
        TimelineMove move;
        auto result = planTimelineMove(*playback.animation(), selection, direction, move);
        final switch (result) {
            case TimelineMoveResult.ready:
                if (move.apply(*playback.animation(), true)) {
                    incActionPush(new TimelineEditAction!TimelineMove(incActivePuppet(), playback.name, move,
                        "Move selected keyframes", "Restore selected keyframes"));
                    selection = move.destination;
                    incAnimationRender();
                    break;
                }
                goto case TimelineMoveResult.stale;
            case TimelineMoveResult.outside:
                incSetStatus(_("The selected keyframes would leave the animation."));
                break;
            case TimelineMoveResult.collision:
                incSetStatus(_("A target frame already has a keyframe in that track."));
                break;
            case TimelineMoveResult.stale:
                selection = null;
                incSetStatus(_("The selected keyframes changed. Select them again."));
                break;
            case TimelineMoveResult.empty:
                break;
        }
    }

    void drawCurvePopup(AnimationPlaybackRef playback) {
        if (!igBeginPopup("##CurveEditor")) return;
        scope(exit) igEndPopup();
        if (!playback || playback !is curveAnimation) {
            igCloseCurrentPopup();
            return;
        }
        auto result = incCurveControls(curve, draggedCurveHandle);
        if (result == CurvePopupResult.pending) return;
        if (result == CurvePopupResult.apply) {
            if (curve.apply(*playback.animation(), true)) {
                incActionPush(new TimelineEditAction!CurveEdit(incActivePuppet(), playback.name, curve,
                    "Edit animation curve", "Restore animation curve"));
                incAnimationRender();
            } else {
                incSetStatus(_("The selected curve changed. Select it again."));
            }
        }
        igCloseCurrentPopup();
    }

    void drawHeaders() {

        float tlWidth = incAnimationGetTimelineWidth();

        // BG Color
        auto origBG = igGetStyle().Colors[ImGuiCol.ChildBg];
        igPushStyleColor(ImGuiCol.ChildBg, ImVec4(0, 0, 0, 0.25));
        if (igBeginChild("HEADERS_ROOT", ImVec2(tlWidth, widgetHeight), false, ImGuiWindowFlags.NoScrollbar | ImGuiWindowFlags.NoScrollWithMouse)) {

            // Get scroll
            scroll = clamp(scroll, 0, igGetScrollMaxY());
            igSetScrollY(scroll);
            

            // Draw headers
            igPushStyleColor(ImGuiCol.ChildBg, origBG);
                if (incAnimationGet()) {
                    foreach(i; 0..incAnimationGet().animation().lanes.length) {
                        AnimationLane* lane = &incAnimationGet().animation().lanes[i];

                        igPushID(cast(int)i);
                            if (igBeginPopup("###OPTIONS")) {
                                if (igBeginMenu(__("Interpolation"))) {
                                    if (igMenuItem(__("Nearest"), null, lane.interpolation == InterpolateMode.Nearest)) {
                                        lane.interpolation = InterpolateMode.Nearest;
                                    }
                                    if (igMenuItem(__("Stepped"), null, lane.interpolation == InterpolateMode.Stepped)) {
                                        lane.interpolation = InterpolateMode.Stepped;
                                    }
                                    if (igMenuItem(__("Linear"), null, lane.interpolation == InterpolateMode.Linear)) {
                                        lane.interpolation = InterpolateMode.Linear;
                                    }
                                    if (igMenuItem(__("Cubic"), null, lane.interpolation == InterpolateMode.Cubic)) {
                                        lane.interpolation = InterpolateMode.Cubic;
                                    }
                                    igEndMenu();
                                }

                                if (igBeginMenu(__("Merge Mode"))) {

                                    // TODO: These merge modes are broken, disable setting them.
                                    igBeginDisabled(true);
                                        if (igMenuItem(__("Additive"), null, lane.mergeMode == ParamMergeMode.Additive)) {
                                            lane.mergeMode = ParamMergeMode.Additive;
                                        }
                                        if (igMenuItem(__("Multiplicative"), null, lane.mergeMode == ParamMergeMode.Multiplicative)) {
                                            lane.mergeMode = ParamMergeMode.Multiplicative;
                                        }
                                    igEndDisabled();

                                    if (igMenuItem(__("Forced"), null, lane.mergeMode == ParamMergeMode.Forced)) {
                                        lane.mergeMode = ParamMergeMode.Forced;
                                    }
                                    igEndMenu();
                                }

                                if (igMenuItem(__("Delete"))) {
                                    import std.algorithm.mutation : remove;
                                    incAnimationGet().animation().lanes = 
                                        incAnimationGet().animation().lanes.remove(i);
                                    selection = null;

                                    // Whew, end early
                                    igEndPopup();
                                    igPopID();
                                    igPopStyleColor();
                                    igEndChild();
                                    igPopStyleColor();
                                    return;
                                }
                                igEndPopup();
                            }
                            incAnimationLaneHeader(*lane, tlWidth, incAnimationGetTrackHeights()[i]);
                            igOpenPopupOnItemClick("###OPTIONS", ImGuiPopupFlags.MouseButtonRight);
                        igPopID();
                    }
                }
            igPopStyleColor();


            incHeaderResizer(tlWidth, false);
        }
        igEndChild();
        igPopStyleColor();
    }

    void drawTracks() {
        igSameLine(0, 0);
        igPushStyleVar(ImGuiStyleVar.ItemSpacing, ImVec2(0, 0));
        igPushStyleColor(ImGuiCol.ChildBg, ImVec4(0, 0, 0, 0.033));
            if (igBeginChild("LANES_ROOT", ImVec2(0, widgetHeight), false, ImGuiWindowFlags.NoScrollbar | ImGuiWindowFlags.NoScrollWithMouse)) {
                
                
                // Set scroll
                igSetScrollY(scroll);

                if (incAnimationGet()) {
                    auto playback = incAnimationGet();
                    auto animation = playback.animation();
                    auto io = igGetIO();
                    ImVec2 clipMin, clipMax;
                    auto drawList = igGetWindowDrawList();
                    ImDrawList_GetClipRectMin(&clipMin, drawList);
                    ImDrawList_GetClipRectMax(&clipMax, drawList);
                    auto width = clipMax.x - clipMin.x;
                    bool hovered = igIsWindowHovered(ImGuiHoveredFlags.None);
                    bool extend = (io.KeyMods & ImGuiModFlags.Ctrl) != 0;
                    if (hovered && extend && !(io.KeyMods & ImGuiModFlags.Shift) && io.MouseWheel != 0) {
                        auto view = timelineZoomAt(TimelineView(zoom, hscroll), io.MousePos.x - clipMin.x,
                                                   width, animation.length, animation.timestep, io.MouseWheel);
                        zoom = cast(float)view.zoom;
                        hscroll = cast(float)view.scroll;
                    }
                    hscroll = clamp(hscroll, 0, cast(float)timelineScrollLimit(animation.length, width, zoom));
                    igSetScrollX(hscroll);
                    incBeginTimelinePlayhead(*incAnimationGet().animation, zoom);
                        foreach(i, ref lane; incAnimationGet().animation().lanes) {
                            float frame;
                            float offset;
                            int key;
                            incTimelineLane(lane, *incAnimationGet().animation, zoom, cast(int)i, &frame, &offset,
                                            selection, &key);

                            if (hovered && frame > -1) {
                                bool clicked = igIsMouseClicked(ImGuiMouseButton.Left, false);
                                bool onKey = key >= 0 && lane.paramRef !is null;
                                if (clicked && onKey)
                                    selectTimelineKey(selection, TimelineKey(lane.paramRef, key), extend);
                                else if (clicked && !extend)
                                    selection = null;
                                if (!extend && igIsMouseDown(ImGuiMouseButton.Left)) {
                                    playback.seek(onKey ? key : cast(int)round(frame));
                                    incAnimationRender();
                                }

                                if (!extend && lane.paramRef && lane.paramRef.targetParam &&
                                    igIsMouseDoubleClicked(ImGuiMouseButton.Left)) {
                                    auto param = lane.paramRef.targetParam;
                                    auto axis = lane.paramRef.targetAxis;
                                    auto value = param.unmapAxis(axis, offset);

                                    if (!incAnimationKeyframeRemove(param, axis)) incAnimationKeyframeAdd(param, axis, value);
                                    selection = null;
                                }
                            }
                        }
                    incEndTimelinePlayhead(*incAnimationGet().animation, zoom, incAnimationGet().hframe);
                }
            }
            igEndChild();
        igPopStyleColor();
        igPopStyleVar();
    }

protected:
    override
    void onBeginUpdate() {
        igPushStyleVar(ImGuiStyleVar.WindowPadding, ImVec2(0, 0));
        igPushStyleVar(ImGuiStyleVar.ChildBorderSize, 0);
        super.onBeginUpdate();
    }

    override
    void onEndUpdate() {
        super.onEndUpdate();
        igPopStyleVar(2);
    }

    override
    void onUpdate() {
        bool inAnimMode = incEditMode() == EditMode.AnimEdit;

        AnimationPlaybackRef anim = incAnimationGet();
        if (!inAnimMode || anim !is selectionAnimation) {
            selection = null;
            selectionAnimation = anim;
        }

        igPushID("TopBar");
            igBeginDisabled(!inAnimMode);
            if (incBeginInnerToolbar(24)) {
                
                
                igBeginDisabled(!anim);
                    auto player = incAnimationPlayerGet();
                    if (incToolbarButton(player.snapToFramerate ? "" : "", 32)) {
                        player.snapToFramerate = !player.snapToFramerate;
                    }
                    incTooltip(_("Lock playback to animation framerate"));

                    if (incToolbarButton("", 32)) {
                        anim.stop(igIsKeyDown(ImGuiKey.LeftShift) || igIsKeyDown(ImGuiKey.RightShift));
                    }

                    if (incToolbarButton(anim && !(!anim.playing || anim.paused) ? "" : "", 32)) {
                        if (!anim.playing || anim.paused) anim.play(true);
                        else anim.pause();
                    }
                igEndDisabled();
            }
            incEndInnerToolbar();
            igEndDisabled();
        igPopID();

        // Widget height is used in all cases
        widgetHeight = incAvailableSpace().y-24;

        // Don't render contents if not in animation edit mode
        if (inAnimMode) {
            if (igIsWindowHovered(ImGuiHoveredFlags.ChildWindows)) {

                if ((igGetIO().KeyMods & ImGuiModFlags.Shift) == ImGuiModFlags.Shift) {    
                    float delta = (igGetIO().MouseWheel*1024*zoom)*deltaTime();
                    version(osx) hscroll += delta;
                    else hscroll -= delta;
                } else if (!(igGetIO().KeyMods & ImGuiModFlags.Ctrl)) {

                    float delta = (igGetIO().MouseWheel*1024)*deltaTime();
                    version(osx) scroll += delta;
                    else scroll -= delta;
                }

                
            }

            drawHeaders();
            drawTracks();
        } else {
            incDummy(ImVec2(0, widgetHeight-3));
        }

        igPushID("BottomBar");
            if (incBeginInnerToolbar(24, false, false)) {
                import std.format : format;

                int s, ms;
                int f = 1, fs = 1;
                int mx;
                if (anim) {
                    s = anim.seconds;
                    ms = anim.miliseconds;
                    f = anim.frame;
                    fs = anim.frames;
                    mx = max(1, cast(int)fs.text.length);
                }

                incToolbarText(("%0"~mx.text~"d/%0"~mx.text~"d").format(f, fs));
                incToolbarSeparator();
                incToolbarText("%ss %sms".format(s, ms));
                incToolbarSeparator();
                igBeginDisabled(!inAnimMode || !anim || !selection.length);
                if (incToolbarButton("-1", 32)) nudgeSelection(anim, -1);
                incTooltip(_("Move selected keyframes one frame earlier (Ctrl-click to select multiple)."));
                if (incToolbarButton("+1", 32)) nudgeSelection(anim, 1);
                incTooltip(_("Move selected keyframes one frame later."));
                igEndDisabled();
                igBeginDisabled(!inAnimMode || !anim || selection.length != 1);
                const openCurve = incToolbarButton(__("Curve"), 68);
                igEndDisabled();
                incTooltip(_("Select the keyframe at the end of a curve segment."));
                if (openCurve) {
                    if (prepareCurveEdit(*anim.animation(), selection[0], curve)) {
                        curveAnimation = anim;
                        draggedCurveHandle = 0;
                        igOpenPopup("##CurveEditor");
                    } else {
                        incSetStatus(_("Select the keyframe at the end of a curve segment."));
                    }
                }
                drawCurvePopup(anim);
            }
            incEndInnerToolbar();
        igPopID();

        if (!inAnimMode) {
            incLabelOver(_("Not in Animation Edit mode..."), ImVec2(0, 0), true);
            return;
        }
    }

public:
    this() {
        super("Timeline", _("Timeline"), false);
        this.flags |= ImGuiWindowFlags.NoScrollbar | ImGuiWindowFlags.NoScrollWithMouse;
    }
}

/**
    Generate timeline panel
*/
mixin incPanel!TimelinePanel;
