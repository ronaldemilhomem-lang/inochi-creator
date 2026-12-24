#pragma once

#include <windows.h>
#include <unknwn.h>

#include <utility>

namespace pngtube {

// Ponteiro para um objeto do Windows, que se solta sozinho.
template <typename T>
class Com {
public:
    Com() = default;
    Com(const Com& o) : p_(o.p_) { if (p_ != nullptr) p_->AddRef(); }
    Com(Com&& o) noexcept : p_(std::exchange(o.p_, nullptr)) {}
    Com& operator=(Com o) noexcept {
        std::swap(p_, o.p_);
        return *this;
    }
    ~Com() { if (p_ != nullptr) p_->Release(); }

    T* get() const noexcept { return p_; }
    T* operator->() const noexcept { return p_; }
    explicit operator bool() const noexcept { return p_ != nullptr; }
    T** receber() noexcept {
        *this = {};
        return &p_;
    }
    void** receber_como() noexcept { return reinterpret_cast<void**>(receber()); }
    template <typename U>
    Com<U> como() const {
        Com<U> u;
        if (p_ != nullptr) p_->QueryInterface(__uuidof(U), u.receber_como());
        return u;
    }

private:
    T* p_ = nullptr;
};

} // namespace pngtube
