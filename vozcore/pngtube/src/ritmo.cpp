#include "ritmo.hpp"

#include <thread>

#if defined(_WIN32)
#include <windows.h>
#ifndef CREATE_WAITABLE_TIMER_HIGH_RESOLUTION
#define CREATE_WAITABLE_TIMER_HIGH_RESOLUTION 0x00000002
#endif
#endif

namespace pngtube {

#if defined(_WIN32)
Ritmo::Ritmo()
    : temporizador_(CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS)) {
    // Antes do Windows 10 1803 só existe o comum.
    if (temporizador_ == nullptr) temporizador_ = CreateWaitableTimerExW(nullptr, nullptr, 0, TIMER_ALL_ACCESS);
}
Ritmo::~Ritmo() {
    if (temporizador_ != nullptr) CloseHandle(temporizador_);
}
#else
Ritmo::Ritmo() = default;
Ritmo::~Ritmo() = default;
#endif

void Ritmo::esperar(std::chrono::nanoseconds periodo) {
    const auto agora = Relogio::now();
    proximo_ += std::chrono::duration_cast<Relogio::duration>(periodo);
    if (proximo_ <= agora) {
        if (agora - proximo_ > periodo) proximo_ = agora;
        return;
    }
    if (proximo_ > agora + periodo) proximo_ = agora + std::chrono::duration_cast<Relogio::duration>(periodo);
#if defined(_WIN32)
    if (temporizador_ != nullptr) {
        LARGE_INTEGER quando;
        quando.QuadPart = -(std::chrono::duration_cast<std::chrono::nanoseconds>(proximo_ - agora).count() / 100);
        if (SetWaitableTimer(temporizador_, &quando, 0, nullptr, nullptr, FALSE)) {
            WaitForSingleObject(temporizador_, 1100);
            return;
        }
    }
#endif
    std::this_thread::sleep_until(proximo_);
}

} // namespace pngtube
