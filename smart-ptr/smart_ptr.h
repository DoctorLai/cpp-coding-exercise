#ifndef SMART_PTR_H
#define SMART_PTR_H

#include <cstddef>
#include <memory>
#include <new>
#include <type_traits>
#include "cpp_utility.h"
#include "ref_block_base.h"

// forward declarations
template <typename T> class SharedPtr;

template <typename T> class WeakPtr;

template <typename T, typename... Args>
SharedPtr<T>
MakeShared(Args&&... args);

template <typename T> class SharedPtr
{
    // WeakPtr::lock and MakeShared use the private constructor
    friend class WeakPtr<T>;
    template <typename U, typename... Args>
    friend SharedPtr<U>
    MakeShared(Args&&... args);

  private:
    T* m_ptr = nullptr;

    RefBlockBase* m_block = nullptr;

    // adopts one shared reference that the caller has already counted
    SharedPtr(T* ptr, RefBlockBase* block) noexcept : m_ptr(ptr), m_block(block) {}

  public:
    // --- constructors ---

    // empty
    SharedPtr() noexcept = default;

    // takes ownership of a raw pointer
    explicit SharedPtr(T* ptr) : SharedPtr(ptr, std::default_delete<T>()) {}

    // empty, from nullptr
    SharedPtr(std::nullptr_t) noexcept : SharedPtr() {}

    // takes ownership of a raw pointer that the deleter releases
    template <
        typename Y,
        typename D,
        typename =
            typename std::enable_if<!std::is_convertible<typename std::decay<D>::type, RefBlockBase*>::value>::type>
    SharedPtr(Y* ptr, D&& deleter) : m_ptr(ptr)
    {
        using DeleterType = typename std::decay<D>::type;
        DeleterType deleter_copy = utility::forward<D>(deleter);
        try {
            // allocate the control block
            m_block = new RefBlockImpl<Y, DeleterType>(ptr, deleter_copy);
        } catch (...) {
            // if the control block cannot be allocated, release the pointer before rethrowing
            deleter_copy(ptr);
            throw;
        }
    }

    // move constructor
    SharedPtr(SharedPtr&& other) noexcept : m_ptr(other.m_ptr), m_block(other.m_block)
    {
        other.m_ptr = nullptr;
        other.m_block = nullptr;
    }

    // --- destructor ---
    ~SharedPtr() noexcept
    {
        if (m_block) {
            m_block->decrement_shared();
        }
    }

    // --- copy control ---
    SharedPtr(const SharedPtr& other) noexcept : m_ptr(other.m_ptr), m_block(other.m_block)
    {
        if (m_block) {
            m_block->increment_shared();
        }
    }

    // The assignment operators use copy-and-swap: the new value is acquired before the old one is released, so
    // assigning from an object that the old value keeps alive, as in node = node->next, is safe.
    SharedPtr&
    operator=(const SharedPtr& other) noexcept
    {
        SharedPtr(other).swap(*this);
        return *this;
    }

    SharedPtr&
    operator=(SharedPtr&& other) noexcept
    {
        SharedPtr(utility::move(other)).swap(*this);
        return *this;
    }

    SharedPtr&
    operator=(std::nullptr_t) noexcept
    {
        SharedPtr().swap(*this);
        return *this;
    }

    void
    swap(SharedPtr& other) noexcept
    {
        T* ptr = m_ptr;
        m_ptr = other.m_ptr;
        other.m_ptr = ptr;

        RefBlockBase* block = m_block;
        m_block = other.m_block;
        other.m_block = block;
    }

    T*
    get() const noexcept
    {
        return m_ptr;
    }

    T&
    operator*() const noexcept
    {
        return *m_ptr;
    }
    T*
    operator->() const noexcept
    {
        return m_ptr;
    }

    std::size_t
    use_count() const noexcept
    {
        return m_block ? m_block->m_shared_count.load() : 0;
    }

    explicit
    operator bool() const noexcept
    {
        return m_ptr != nullptr;
    }
};

template <typename T> class WeakPtr
{
  private:
    // Keeping the address is safe even after the object is destroyed, because it is only used once lock() has
    // proved that the object is still alive. std::weak_ptr stores it for the same reason.
    T* m_ptr = nullptr;
    RefBlockBase* m_block = nullptr;

  public:
    WeakPtr() noexcept = default;

    WeakPtr(const SharedPtr<T>& shared) noexcept : m_ptr(shared.m_ptr), m_block(shared.m_block)
    {
        if (m_block) {
            m_block->increment_weak();
        }
    }

    // Each WeakPtr holds one weak reference, so it needs all five special member functions (the rule of five):
    // a copy counts another reference, and a move transfers the existing one.
    WeakPtr(const WeakPtr& other) noexcept : m_ptr(other.m_ptr), m_block(other.m_block)
    {
        if (m_block) {
            m_block->increment_weak();
        }
    }

    WeakPtr(WeakPtr&& other) noexcept : m_ptr(other.m_ptr), m_block(other.m_block)
    {
        other.m_ptr = nullptr;
        other.m_block = nullptr;
    }

    WeakPtr&
    operator=(const WeakPtr& other) noexcept
    {
        WeakPtr(other).swap(*this);
        return *this;
    }

    WeakPtr&
    operator=(WeakPtr&& other) noexcept
    {
        WeakPtr(utility::move(other)).swap(*this);
        return *this;
    }

    ~WeakPtr() noexcept
    {
        if (m_block) {
            m_block->decrement_weak();
        }
    }

    void
    swap(WeakPtr& other) noexcept
    {
        T* ptr = m_ptr;
        m_ptr = other.m_ptr;
        other.m_ptr = ptr;

        RefBlockBase* block = m_block;
        m_block = other.m_block;
        other.m_block = block;
    }

    bool
    expired() const noexcept
    {
        return !m_block || m_block->m_shared_count.load(std::memory_order_acquire) == 0;
    }

    SharedPtr<T>
    lock() const noexcept
    {
        // try_increment_shared refuses to revive a count that has already reached zero
        if (m_block && m_block->try_increment_shared()) {
            return SharedPtr<T>(m_ptr, m_block);
        }
        return SharedPtr<T>();
    }
};

template <typename T, typename... Args>
SharedPtr<T>
MakeShared(Args&&... args)
{
    // one allocation holds both the control block and the object
    RefBlockMakeShared<T>* block = new RefBlockMakeShared<T>();

    try {
        // placement new constructs T inside the block; keep the pointer it returns
        block->m_object = ::new (static_cast<void*>(block->m_storage)) T(utility::forward<Args>(args)...);
    } catch (...) {
        delete block;
        throw;
    }

    // adopt the block's initial shared reference
    return SharedPtr<T>(block->m_object, block);
}

#endif
