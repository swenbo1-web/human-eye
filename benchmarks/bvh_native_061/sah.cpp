// Exact twelve-bin SAH split for the bounded research ABI. The caller owns all buffers.
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <intrin.h>
#include <tuple>

using I = std::int64_t;
using U = std::uint64_t;

struct Wide {
    U hi, lo;
};

static Wide product(U a, U b) {
    U hi;
    U lo = _umul128(a, b, &hi);
    return {hi, lo};
}

static Wide add(Wide a, Wide b) {
    U lo = a.lo + b.lo;
    return {a.hi + b.hi + (lo < a.lo), lo};
}

static Wide scale(Wide a, U factor) {
    auto low = product(a.lo, factor);
    return {a.hi * factor + low.hi, low.lo};
}

struct Bin {
    int count = 0;
    I box[6]{};

    void include(const I* row, int size) {
        if (!size) return;
        if (!count) {
            std::copy_n(row, 6, box);
        } else {
            for (int j = 0; j < 3; ++j) {
                box[j] = std::min(box[j], row[j]);
                box[j+3] = std::max(box[j+3], row[j+3]);
            }
        }
        count += size;
    }

    Wide cost() const {
        U x = box[3] - box[0], y = box[4] - box[1], z = box[5] - box[2];
        return scale(add(add(product(x,y), product(y,z)), product(z,x)), count);
    }
};

extern "C" __declspec(dllexport) int sah_split(const I* rows, int row_count, const int* ids,
                                              int n, int* order, I* bounds) {
    if (!rows || !ids || !order || !bounds || n < 2 || n > 511 || n > row_count || row_count > 511) return -1;
    constexpr I limit = I{1} << 55;
    Bin whole;
    I low[3]{}, high[3]{};
    for (int i = 0; i < n; ++i) {
        if (ids[i] < 0 || ids[i] >= row_count) return -1;
        const I* row = rows + 9*ids[i];
        for (int j = 0; j < 3; ++j) {
            if (row[j] <= -limit || row[j+3] >= limit || row[j] > row[j+3]) return -2;
            if (row[6+j] != row[j] + row[j+3]) return -1;
            low[j] = i ? std::min(low[j],row[6+j]) : row[6+j];
            high[j] = i ? std::max(high[j],row[6+j]) : row[6+j];
        }
        whole.include(row, 1);
    }
    std::copy_n(whole.box, 6, bounds);
    int axis = -1, split = 0, left_count = 0;
    std::tuple<U,U,int,int,int> best{};
    for (int j = 0; j < 3; ++j) {
        I span = high[j] - low[j];
        if (!span) continue;
        Bin bins[12]{}, right[12]{}, left;
        for (int i = 0; i < n; ++i) {
            const I* row = rows + 9*ids[i];
            auto slot = std::min<I>(11, (row[6+j]-low[j])*12 / span);
            bins[slot].include(row, 1);
        }
        for (int b = 11; b >= 1; --b) {
            if (b < 11) right[b] = right[b+1];
            right[b].include(bins[b].box, bins[b].count);
        }
        for (int b = 0; b < 11; ++b) {
            if (!bins[b].count) continue;
            left.include(bins[b].box, bins[b].count);
            auto& other = right[b+1];
            if (std::min(left.count, other.count) < std::max(1,n>>4)) continue;
            Wide cost = add(left.cost(), other.cost());
            auto key = std::make_tuple(cost.hi,cost.lo,std::abs(left.count-other.count),j,b+1);
            if (axis < 0 || key < best) {
                best = key;
                axis = j;
                split = b+1;
                left_count = left.count;
            }
        }
    }
    if (axis < 0) {
        axis = 0;
        for (int j = 1; j < 3; ++j)
            if (bounds[j+3]-bounds[j] > bounds[axis+3]-bounds[axis]) axis = j;
        std::copy_n(ids, n, order);
        std::sort(order, order+n, [&](int a, int b) {
            return std::tie(rows[9*a+6+axis],a) < std::tie(rows[9*b+6+axis],b);
        });
        return n/2;
    }
    I cut = low[axis] + (split*(high[axis]-low[axis])+11)/12;
    int l = 0, r = left_count;
    for (int i = 0; i < n; ++i) {
        if (rows[9*ids[i]+6+axis] < cut) order[l++] = ids[i];
        else order[r++] = ids[i];
    }
    return left_count;
}
