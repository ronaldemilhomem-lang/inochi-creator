// Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
#include "fisica.h"
#include "PositionBasedDynamics/PositionBasedDynamics.h"
#include "PositionBasedDynamics/XPBD.h"
#include "box2d/box2d.h"

#include <algorithm>
#include <cmath>
#include <memory>

namespace {
constexpr float dt = 1.0f / 120;
constexpr float twoPi = 6.283185307179586f;

bool inRange(float value, float minimum, float maximum) {
    return std::isfinite(value) && value >= minimum && value <= maximum;
}

b2Vec2 toBox(const Vector3r& value) {
    return {value.x(), value.y()};
}
}

struct P09Scene {
    uint32_t model;
    P09Config config;
    float stiffness;
    float restLength;
    float angularDecay;
    float radialDecay;
    Vector3r anchor = Vector3r::Zero();
    Vector3r position = Vector3r::Zero();
    Vector3r velocity = Vector3r::Zero();
    bool usable = true;
    b2WorldId world = b2_nullWorldId;
    b2BodyId pivot = b2_nullBodyId;
    b2BodyId body = b2_nullBodyId;

    P09Scene(uint32_t kind, const P09Config& settings)
        : model(kind), config(settings),
          stiffness(std::pow(twoPi * settings.frequency_hz, 2)),
          restLength(spring() ? settings.length_m - settings.gravity_m_s2 / stiffness : settings.length_m),
          angularDecay(std::exp(-2 * std::sqrt(settings.gravity_m_s2 / settings.length_m) * settings.angle_damping * dt)),
          radialDecay(std::exp(-2 * twoPi * settings.frequency_hz * settings.length_damping * dt)) {}

    ~P09Scene() {
        if (B2_IS_NON_NULL(world)) b2DestroyWorld(world);
    }

    bool box() const { return model == P09_BOX2D_RIGID || model == P09_BOX2D_SPRING; }
    bool spring() const { return model == P09_XPBD_SPRING || model == P09_BOX2D_SPRING; }

    bool reset(float x, float y) {
        const Vector3r nextAnchor(x, y, 0);
        const Vector3r nextPosition = nextAnchor + Vector3r(0, config.length_m, 0);
        if (box()) {
            auto wd = b2DefaultWorldDef();
            wd.gravity = {0, config.gravity_m_s2};
            wd.enableSleep = false;
            const auto nextWorld = b2CreateWorld(&wd);
            if (B2_IS_NULL(nextWorld)) return false;
            auto bd = b2DefaultBodyDef();
            bd.type = b2_kinematicBody;
            bd.position = toBox(nextAnchor);
            const auto nextPivot = b2CreateBody(nextWorld, &bd);
            bd.type = b2_dynamicBody;
            bd.position = toBox(nextPosition);
            bd.fixedRotation = true;
            const auto nextBody = b2CreateBody(nextWorld, &bd);
            if (B2_IS_NULL(nextPivot) || B2_IS_NULL(nextBody)) {
                b2DestroyWorld(nextWorld);
                return false;
            }
            b2MassData mass{};
            mass.mass = 1;
            b2Body_SetMassData(nextBody, mass);
            auto jd = b2DefaultDistanceJointDef();
            jd.bodyIdA = nextPivot;
            jd.bodyIdB = nextBody;
            jd.length = restLength;
            jd.enableSpring = spring();
            jd.hertz = config.frequency_hz;
            jd.dampingRatio = config.length_damping;
            if (B2_IS_NULL(b2CreateDistanceJoint(nextWorld, &jd))) {
                b2DestroyWorld(nextWorld);
                return false;
            }
            if (B2_IS_NON_NULL(world)) b2DestroyWorld(world);
            world = nextWorld;
            pivot = nextPivot;
            body = nextBody;
        }
        anchor = nextAnchor;
        position = nextPosition;
        velocity.setZero();
        usable = true;
        return true;
    }

    void damp(float radialFactor) {
        Vector3r direction = position - anchor;
        const float distance = direction.norm();
        if (distance < 1e-6f) return;
        direction /= distance;
        const Vector3r radial = direction * velocity.dot(direction);
        velocity = angularDecay * (velocity - radial) + radialFactor * radial;
    }

    bool step() {
        if (box()) {
            damp(1); // The distance joint already supplies radial damping.
            b2Body_SetLinearVelocity(body, toBox(velocity));
            b2World_Step(world, dt, 4);
            auto p = b2Body_GetPosition(body);
            auto v = b2Body_GetLinearVelocity(body);
            position = Vector3r(p.x, p.y, 0);
            velocity = Vector3r(v.x, v.y, 0);
        } else {
            damp(spring() ? radialDecay : 1);
            velocity.y() += config.gravity_m_s2 * dt;
            Vector3r predicted = position + velocity * dt;
            Vector3r pivotCorrection = Vector3r::Zero(), bobCorrection = Vector3r::Zero();
            if (spring()) {
                Real lambda = 0;
                PBD::XPBD::solve_DistanceConstraint(anchor, 0, predicted, 1, restLength,
                                                    stiffness, dt, lambda, pivotCorrection, bobCorrection);
            } else {
                PBD::PositionBasedDynamics::solve_DistanceConstraint(anchor, 0, predicted, 1, restLength,
                                                                     1, pivotCorrection, bobCorrection);
            }
            predicted += bobCorrection;
            velocity = (predicted - position) / dt;
            position = predicted;
        }
        return position.allFinite() && velocity.allFinite();
    }
};

static_assert(sizeof(float) == 4 && sizeof(P09Config) == 20 && sizeof(P09Sample) == 8);

uint32_t p09_abi_version(void) { return 1; }

int32_t p09_create(uint32_t model, const P09Config* config, P09Scene** out) {
    if (out == nullptr) return P09_ARGUMENT;
    *out = nullptr;
    if (config == nullptr || model > P09_BOX2D_SPRING ||
        !inRange(config->length_m, 0.01f, 10) || !inRange(config->gravity_m_s2, 0, 100) ||
        !inRange(config->frequency_hz, 0.1f, 40) ||
        !inRange(config->angle_damping, 0, 1) || !inRange(config->length_damping, 0, 1)) return P09_ARGUMENT;
    try {
        auto scene = std::make_unique<P09Scene>(model, *config);
        if (scene->restLength < 0.005f) return P09_ARGUMENT;
        if (!scene->reset(0, 0)) return P09_SIMULATION;
        *out = scene.release();
        return P09_OK;
    } catch (...) {
        return P09_SIMULATION;
    }
}

int32_t p09_advance(P09Scene* scene, uint32_t ticks, float x, float y, P09Sample* sample) {
    if (!scene || !sample || !inRange(x, -2000, 2000) || !inRange(y, -2000, 2000)) return P09_ARGUMENT;
    try {
        if (!scene->usable) return P09_SIMULATION;
        if (ticks) {
            scene->anchor = Vector3r(x, y, 0);
            if (scene->box()) b2Body_SetTransform(scene->pivot, toBox(scene->anchor), b2Rot_identity);
            for (uint32_t i = 0; i < std::min(ticks, uint32_t{1200}); ++i) {
                if (!scene->step()) {
                    scene->usable = false;
                    return P09_SIMULATION;
                }
            }
        }
        const Vector3r relative = (scene->position - scene->anchor) / scene->config.length_m;
        *sample = {relative.x(), 1 - relative.y()};
        return P09_OK;
    } catch (...) {
        scene->usable = false;
        return P09_SIMULATION;
    }
}

int32_t p09_reset(P09Scene* scene, float x, float y) {
    if (!scene || !inRange(x, -2000, 2000) || !inRange(y, -2000, 2000)) return P09_ARGUMENT;
    try {
        return scene->reset(x, y) ? P09_OK : P09_SIMULATION;
    } catch (...) {
        return P09_SIMULATION;
    }
}

void p09_destroy(P09Scene* scene) { delete scene; }
