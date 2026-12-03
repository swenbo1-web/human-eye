// Exact twelve-bin SAH split for the same bounded x64 ABI as sah.cpp.
use std::slice;

#[derive(Clone, Copy, Default)]
struct Bin {
    count: usize,
    bounds: [i64; 6],
}

impl Bin {
    fn include(&mut self, row: &[i64], size: usize) {
        if size == 0 { return; }
        if self.count == 0 {
            self.bounds.copy_from_slice(&row[..6]);
        } else {
            for j in 0..3 {
                self.bounds[j] = self.bounds[j].min(row[j]);
                self.bounds[j+3] = self.bounds[j+3].max(row[j+3]);
            }
        }
        self.count += size;
    }

    fn cost(&self) -> u128 {
        let [x,y,z] = [0,1,2].map(|j| (self.bounds[j+3] - self.bounds[j]) as u128);
        (x*y + y*z + z*x) * self.count as u128
    }
}

fn split(rows: &[[i64; 9]], ids: &[i32], order: &mut [i32], bounds: &mut [i64]) -> i32 {
    let mut whole = Bin::default();
    let mut low = [i64::MAX; 3];
    let mut high = [i64::MIN; 3];
    let limit = 1i64 << 55;
    for &index in ids {
        let Some(row) = rows.get(index as usize) else { return -1 };
        for j in 0..3 {
            if row[j] <= -limit || row[j+3] >= limit || row[j] > row[j+3] { return -2; }
            if row[j+6] != row[j] + row[j+3] { return -1; }
            low[j] = low[j].min(row[j+6]);
            high[j] = high[j].max(row[j+6]);
        }
        whole.include(row, 1);
    }
    bounds.copy_from_slice(&whole.bounds);
    let mut best = None;
    let mut left_count = 0;
    let min_side = 1.max(ids.len() >> 4);
    for j in 0..3 {
        let span = high[j] - low[j];
        if span == 0 { continue; }
        let mut bins = [Bin::default(); 12];
        let mut right = [Bin::default(); 12];
        for &index in ids {
            let row = &rows[index as usize];
            let b = (11.min((row[j+6]-low[j])*12 / span)) as usize;
            bins[b].include(row, 1);
        }
        for b in (1..12).rev() {
            if b < 11 { right[b] = right[b+1]; }
            right[b].include(&bins[b].bounds, bins[b].count);
        }
        let mut left = Bin::default();
        for b in 0..11 {
            if bins[b].count == 0 { continue; }
            left.include(&bins[b].bounds, bins[b].count);
            let other = &right[b+1];
            if left.count.min(other.count) < min_side { continue; }
            let key = (left.cost()+other.cost(), left.count.abs_diff(other.count), j, b+1);
            if best.is_none_or(|old| key < old) {
                best = Some(key);
                left_count = left.count;
            }
        }
    }
    let Some((_,_,axis,bin)) = best else {
        let mut axis = 0;
        for j in 1..3 {
            if bounds[j+3]-bounds[j] > bounds[axis+3]-bounds[axis] { axis = j; }
        }
        order.copy_from_slice(ids);
        order.sort_unstable_by_key(|&i| (rows[i as usize][6+axis],i));
        return (ids.len()/2) as i32;
    };
    let cut = low[axis] + (bin as i64 * (high[axis]-low[axis])+11)/12;
    let (mut l,mut r) = (0,left_count);
    for &index in ids {
        if rows[index as usize][6+axis] < cut {
            order[l] = index;
            l += 1;
        } else {
            order[r] = index;
            r += 1;
        }
    }
    left_count as i32
}

/// The caller supplies a row_count-by-9 input, n input and output indices, and six output coordinates.
/// Pointers refer to aligned, non-overlapping buffers that live for this call.
#[no_mangle]
pub unsafe extern "C" fn sah_split(rows: *const [i64;9], row_count: i32, ids: *const i32,
                                  n: i32, order: *mut i32, bounds: *mut i64) -> i32 {
    if rows.is_null() || ids.is_null() || order.is_null() || bounds.is_null()
        || !(2..=511).contains(&n) || n > row_count || row_count > 511 { return -1; }
    unsafe {
        split(slice::from_raw_parts(rows, row_count as usize), slice::from_raw_parts(ids,n as usize),
              slice::from_raw_parts_mut(order,n as usize), slice::from_raw_parts_mut(bounds,6))
    }
}
