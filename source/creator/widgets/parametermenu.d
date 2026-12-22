/*
    Copyright © 2020-2023, Inochi2D Project
    Copyright © 2026, InochiVTuber
    Distributed under the 2-Clause BSD License, see LICENSE file.
*/
/**
    InochiVTuber B02: the items which add a parameter, taken out of the parameter panel so the
    main menu can show them too.
*/
module creator.widgets.parametermenu;
import creator.actions;
import creator.core.actionstack;
import creator.ext.param;
import creator;
import bindbc.imgui;
import inochi2d;
import i18n;
import std.string;

/**
    Adds a 1D parameter from 0 to 1
*/
void incParameterAddDefault() {
    Parameter param = new ExParameter(
        "Param #%d\0".format(incActivePuppet().parameters.length),
        false
    );
    incActivePuppet().parameters ~= param;
    incActionPush(new ParameterAddAction(param, &incActivePuppet().parameters));
}

/**
    Items which add a parameter, used by the parameter panel and by the main menu
*/
void incParameterAddMenu(string shortcut = "") {
    auto parameters = incActivePuppet().parameters;
    if (igMenuItem(__("Add 1D Parameter (0..1)"), shortcut.toStringz, false, true)) {
        incParameterAddDefault();
    }
    if (igMenuItem(__("Add 1D Parameter (-1..1)"), "", false, true)) {
        Parameter param = new ExParameter(
            "Param #%d\0".format(parameters.length),
            false
        );
        param.min.x = -1;
        param.max.x = 1;
        param.insertAxisPoint(0, 0.5);
        incActivePuppet().parameters ~= param;
        incActionPush(new ParameterAddAction(param, &incActivePuppet().parameters));
    }
    if (igMenuItem(__("Add 2D Parameter (0..1)"), "", false, true)) {
        Parameter param = new ExParameter(
            "Param #%d\0".format(parameters.length),
            true
        );
        incActivePuppet().parameters ~= param;
        incActionPush(new ParameterAddAction(param, &incActivePuppet().parameters));
    }
    if (igMenuItem(__("Add 2D Parameter (-1..+1)"), "", false, true)) {
        Parameter param = new ExParameter(
            "Param #%d\0".format(parameters.length),
            true
        );
        param.min = vec2(-1, -1);
        param.max = vec2(1, 1);
        param.insertAxisPoint(0, 0.5);
        param.insertAxisPoint(1, 0.5);
        incActivePuppet().parameters ~= param;
        incActionPush(new ParameterAddAction(param, &incActivePuppet().parameters));
    }
    if (igMenuItem(__("Add Mouth Shape"), "", false, true)) {
        Parameter param = new ExParameter(
            "Mouth #%d\0".format(parameters.length),
            true
        );
        param.min = vec2(-1, 0);
        param.max = vec2(1, 1);
        param.insertAxisPoint(0, 0.25);
        param.insertAxisPoint(0, 0.5);
        param.insertAxisPoint(0, 0.6);
        param.insertAxisPoint(1, 0.3);
        param.insertAxisPoint(1, 0.5);
        param.insertAxisPoint(1, 0.6);
        incActivePuppet().parameters ~= param;
        incActionPush(new ParameterAddAction(param, &incActivePuppet().parameters));
    }
}
