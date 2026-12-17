#ifndef REF_BLOCK_BASE_H
#define REF_BLOCK_BASE_H

#include <atomic>
#include <cstddef>

#include "cpp_utility.h"

struct RefBlockBase
{
    // The first owner creates the block, so both counts start at one: the shared count counts owners, and the weak
    // count counts weak pointers plus one reference held jointly by all owners.
    std::atomic<std::size_t> m_shared_count{1};
    std::atomic<std::size_t> m_weak_count{1};

    virtual ~RefBlockBase() = default;

    // Type erasure: each derived block knows how to destroy its object and itself.
    virtual void
    dispose_resource() = 0;
    virtual void
    destroy_self() = 0;

    // ---- thread-safe counter operations ----
    void
    increment_shared() noexcept
    {
        m_shared_count.fetch_add(1, std::memory_order_relaxed);
    }

    void
    increment_weak() noexcept
    {
        m_weak_count.fetch_add(1, std::memory_order_relaxed);
    }

    void
    decrement_shared() noexcept
    {
        // fetch_sub returns the previous value. acq_rel makes every owner's use of the object happen before the
        // thread that drops the last reference destroys it.
        if (m_shared_count.fetch_sub(1, std::memory_order_acq_rel) == 1) {
            dispose_resource();
            decrement_weak();
        }
    }

    void
    decrement_weak() noexcept
    {
        if (m_weak_count.fetch_sub(1, std::memory_order_acq_rel) == 1) {
            // no owners and no weak pointers are left, so the block itself can go
            destroy_self();
        }
    }

    bool
    try_increment_shared() noexcept
    {
        std::size_t count = m_shared_count.load(std::memory_order_relaxed);

        while (count != 0) {
            // try to replace count with count + 1; on failure, count is reloaded and the loop retries
            if (m_shared_count.compare_exchange_weak(count, count + 1, std::memory_order_acq_rel)) {
                return true;
            }
        }
        return false;
    }
};

// Block for a pointer adopted with SharedPtr(new Y) or SharedPtr(ptr, deleter).
// Y is the actual type, D is the deleter type.
template <typename Y, typename D> struct RefBlockImpl : public RefBlockBase
{
    Y* m_resource;
    D m_deleter;

    RefBlockImpl(Y* res, D del) : m_resource(res), m_deleter(utility::move(del)) {}

    void
    dispose_resource() override
    {
        m_deleter(m_resource);
    }

    void
    destroy_self() override
    {
        delete this;
    }
};

// Block created by MakeShared: the object lives inside the block, so one allocation holds both.
template <typename T> struct RefBlockMakeShared : public RefBlockBase
{
    // raw storage for one T; an array of unsigned char may provide storage for another object
    alignas(T) unsigned char m_storage[sizeof(T)];
    // the pointer returned by placement new, which is the only valid way to reach the object
    T* m_object = nullptr;

    void
    dispose_resource() override
    {
        // run the destructor but keep the memory; it is freed together with the block
        m_object->~T();
    }

    void
    destroy_self() override
    {
        delete this;
    }
};

#endif
