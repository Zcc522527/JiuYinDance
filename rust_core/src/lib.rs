//! 九阴日常助手视觉核心（Rust）
//!
//! 导出的 C ABI 函数通过 ctypes 调用，不依赖 Python 开发库：
//!   - `jv_version()`      -> 版本号（用于加载自检）
//!   - `jv_match_many()`   -> 在灰度图上并行匹配多个模板（TM_CCOEFF_NORMED + NMS）
//!
//! 约定与 Python 侧 `Utils.ImageUtils.FindImageTemplate` 完全一致：
//!   * 输入都是单通道 uint8 连续内存
//!   * 搜索区域 / ROI 的 clamp 与 `_crop_roi` 相同（非法或装不下则回退整图）
//!   * 每个模板独立 threshold / max_cnt；结果按置信度从高到低；NMS 屏蔽半径与原实现一致
//!   * 输出 left/top 是整帧坐标（ROI 偏移已加回），score 为 f32 置信度
//!
//! 性能：
//!   * 内核按 CPU 运行时选择：AVX-512 VNNI（vpdpbusd，64 像素/指令）> AVX2 > 标量
//!   * 任务级并行：所有模板的所有行块打平成一组任务交给 rayon 线程池
//!   * 线程启动时把优先级降到 BELOW_NORMAL，避免和游戏抢 CPU

use rayon::prelude::*;
use std::os::raw::c_int;
use std::sync::OnceLock;

/// 模板描述（与 Python 侧 ctypes.Structure 字段一一对应，字段顺序/对齐不可改）
#[repr(C)]
pub struct JvTemplate {
    pub data: *const u8,
    pub w: i32,
    pub h: i32,
    pub threshold: f64,
    pub max_cnt: i32,
    pub has_roi: i32,
    pub roi: [i32; 4],
}

unsafe impl Send for JvTemplate {}
unsafe impl Sync for JvTemplate {}

/// 每个并行任务处理的行数：越小并行度越高，但每个任务初始化列和的开销占比越大
const CHUNK_ROWS: usize = 16;
const NMS_MARK: f32 = -1000.0;

static POOL: OnceLock<rayon::ThreadPool> = OnceLock::new();

#[cfg(windows)]
fn lower_thread_priority() {
    #[link(name = "kernel32")]
    extern "system" {
        fn GetCurrentThread() -> isize;
        fn SetThreadPriority(handle: isize, priority: c_int) -> c_int;
    }
    unsafe {
        // THREAD_PRIORITY_BELOW_NORMAL = -1
        SetThreadPriority(GetCurrentThread(), -1);
    }
}

#[cfg(not(windows))]
fn lower_thread_priority() {}

fn pool() -> &'static rayon::ThreadPool {
    POOL.get_or_init(|| {
        let cpus = std::thread::available_parallelism()
            .map(|n| n.get())
            .unwrap_or(4);
        let workers = std::env::var("JIUYIN_VISION_THREADS")
            .ok()
            .and_then(|s| s.trim().parse::<usize>().ok())
            .filter(|n| (1..=64).contains(n))
            .unwrap_or_else(|| (cpus / 2).clamp(2, 8).min(cpus.max(1)));
        rayon::ThreadPoolBuilder::new()
            .num_threads(workers)
            .thread_name(|i| format!("jv-vis-{i}"))
            .start_handler(|_| lower_thread_priority())
            .build()
            .expect("build vision thread pool")
    })
}

/// 版本自检（Python 加载时验证导出符号可用）
#[no_mangle]
pub extern "C" fn jv_version() -> i32 {
    1
}

/// CPU 能力位：bit0 = AVX-512 VNNI 内核可用（主内核），bit1 = AVX2
/// Python 侧只在 bit0 置位时启用（没有 AVX-512 VNNI 的机器保持原 OpenCV 路径性能）
#[no_mangle]
pub extern "C" fn jv_capability() -> i32 {
    let mut bits: i32 = 0;
    #[cfg(target_arch = "x86_64")]
    {
        if is_x86_feature_detected!("avx512f")
            && is_x86_feature_detected!("avx512bw")
            && is_x86_feature_detected!("avx512vnni")
        {
            bits |= 1;
        }
        if is_x86_feature_detected!("avx2") {
            bits |= 2;
        }
    }
    bits
}

fn detect_kind() -> u8 {
    #[cfg(target_arch = "x86_64")]
    {
        if is_x86_feature_detected!("avx512f")
            && is_x86_feature_detected!("avx512bw")
            && is_x86_feature_detected!("avx512vnni")
        {
            2
        } else if is_x86_feature_detected!("avx2") {
            1
        } else {
            0
        }
    }
    #[cfg(not(target_arch = "x86_64"))]
    {
        0
    }
}

// ---------------------------------------------------------------------------
// 内积内核
// ---------------------------------------------------------------------------

#[inline(always)]
unsafe fn dot_scalar(s: *const u8, t: *const i16, tw: usize) -> i32 {
    let mut acc: i32 = 0;
    let mut i = 0usize;
    while i + 4 <= tw {
        acc += *s.add(i) as i32 * *t.add(i) as i32
            + *s.add(i + 1) as i32 * *t.add(i + 1) as i32
            + *s.add(i + 2) as i32 * *t.add(i + 2) as i32
            + *s.add(i + 3) as i32 * *t.add(i + 3) as i32;
        i += 4;
    }
    while i < tw {
        acc += *s.add(i) as i32 * *t.add(i) as i32;
        i += 1;
    }
    acc
}

#[inline(always)]
unsafe fn dot_window_scalar(s: *const u8, sw: usize, t: *const i16, tw: usize, th: usize) -> i64 {
    let mut total: i64 = 0;
    let mut j = 0usize;
    while j < th {
        total += dot_scalar(s.add(j * sw), t.add(j * tw), tw) as i64;
        j += 1;
    }
    total
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
#[inline]
unsafe fn dot_avx2(s: *const u8, t: *const i16, tw: usize) -> i32 {
    use std::arch::x86_64::*;
    let mut acc0 = _mm256_setzero_si256();
    let mut acc1 = _mm256_setzero_si256();
    let mut i = 0usize;
    while i + 16 <= tw {
        let sv = _mm_loadu_si128(s.add(i) as *const __m128i);
        let s16 = _mm256_cvtepu8_epi16(sv);
        let tv = _mm256_loadu_si256(t.add(i) as *const __m256i);
        acc0 = _mm256_add_epi32(acc0, _mm256_madd_epi16(s16, tv));
        i += 16;
    }
    if i + 8 <= tw {
        let sv = _mm_loadl_epi64(s.add(i) as *const __m128i);
        let s16 = _mm256_cvtepu8_epi16(sv);
        let tv = _mm256_loadu_si256(t.add(i) as *const __m256i);
        acc1 = _mm256_add_epi32(acc1, _mm256_madd_epi16(s16, tv));
        i += 8;
    }
    let acc = _mm256_add_epi32(acc0, acc1);
    let lo = _mm256_castsi256_si128(acc);
    let hi = _mm256_extracti128_si256(acc, 1);
    let s128 = _mm_add_epi32(lo, hi);
    let s64 = _mm_add_epi32(s128, _mm_shuffle_epi32(s128, 0x4E));
    let s32 = _mm_add_epi32(s64, _mm_shuffle_epi32(s64, 0xB1));
    let mut total = _mm_cvtsi128_si32(s32);
    while i < tw {
        total += *s.add(i) as i32 * *t.add(i) as i32;
        i += 1;
    }
    total
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2")]
unsafe fn dot_window_avx2(s: *const u8, sw: usize, t: *const i16, tw: usize, th: usize) -> i64 {
    let mut total: i64 = 0;
    let mut j = 0usize;
    while j < th {
        total += dot_avx2(s.add(j * sw), t.add(j * tw), tw) as i64;
        j += 1;
    }
    total
}

/// AVX-512 VNNI：vpdpbusd 一次 64 个 u8×i8 乘积累加到 i32（无饱和、精确）
/// 拆法：T = 128 + t'（t' 作为 i8），Σ S·T = 128·ΣS + Σ S·t'
/// 模板每行按 64 的整数倍对齐（尾部补 0）：窗口尾部用宽 load 读源图时多读的字节乘 0 不影响结果，
/// 只有读源图会越过整图宽度的位置才退到 mask 加载。
#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx512f,avx512bw,avx512vnni")]
unsafe fn dot_window_avx512(
    s: *const u8,
    sw: usize,
    t: *const i8,
    tw: usize,
    tw_pad: usize,
    th: usize,
    safe_full: bool,
) -> i64 {
    use std::arch::x86_64::*;
    let mut acc = _mm512_setzero_si512();
    let mut j = 0usize;
    while j < th {
        let srow = s.add(j * sw);
        let trow = t.add(j * tw_pad);
        let mut i = 0usize;
        while i + 64 <= tw {
            let sv = _mm512_loadu_epi8(srow.add(i) as *const i8);
            let tv = _mm512_loadu_epi8(trow.add(i));
            acc = _mm512_dpbusd_epi32(acc, sv, tv);
            i += 64;
        }
        if i < tw {
            if safe_full {
                let sv = _mm512_loadu_epi8(srow.add(i) as *const i8);
                let tv = _mm512_loadu_epi8(trow.add(i));
                acc = _mm512_dpbusd_epi32(acc, sv, tv);
            } else {
                let rem = tw - i; // 1..=63
                let mask: __mmask64 = (1u64 << rem) - 1;
                let sv = _mm512_maskz_loadu_epi8(mask, srow.add(i) as *const i8);
                let tv = _mm512_maskz_loadu_epi8(mask, trow.add(i));
                acc = _mm512_dpbusd_epi32(acc, sv, tv);
            }
        }
        j += 1;
    }
    _mm512_reduce_add_epi32(acc) as i64
}

// ---------------------------------------------------------------------------
// 模板预处理与匹配任务
// ---------------------------------------------------------------------------

struct Prepared {
    tw: usize,
    th: usize,
    x1: usize,
    y1: usize,
    width: usize,  // 搜索区域宽 (x2 - x1)
    height: usize, // 搜索区域高 (y2 - y1)
    ow: usize,     // 得分矩阵宽
    oh: usize,     // 得分矩阵高
    sum_t: f64,
    var_t: f64,
    inv_n: f64,
    tpl_i16: Vec<i16>,
    tpl_i8: Vec<i8>,
    tw_pad: usize,
    threshold: f64,
    max_cnt: i32,
}

/// ROI（原图坐标）按原 `_crop_roi` 规则 clamp；非法/装不下回退整图
fn resolve_roi(sw: usize, sh: usize, t: &JvTemplate) -> (usize, usize, usize, usize) {
    if t.has_roi == 0 {
        return (0, 0, sw, sh);
    }
    let csw = sw as i32;
    let csh = sh as i32;
    let ax1 = t.roi[0].max(0).min(csw - 1);
    let ay1 = t.roi[1].max(0).min(csh - 1);
    let ax2 = t.roi[2].min(csw).max(ax1 + 1);
    let ay2 = t.roi[3].min(csh).max(ay1 + 1);
    if (ax2 - ax1) < t.w || (ay2 - ay1) < t.h {
        return (0, 0, sw, sh);
    }
    (ax1 as usize, ay1 as usize, ax2 as usize, ay2 as usize)
}

/// 一个模板的匹配任务状态（所有模板的 chunk 任务共享此结构）
struct Job {
    p: Prepared,
    kind: u8,
    scores_ptr: *mut f32,
    out_ptr: *mut f32,
    stride: usize,
}

unsafe impl Send for Job {}
unsafe impl Sync for Job {}

#[inline(always)]
fn score_of(dot: i64, sum_s: i64, sum_sq: i64, p: &Prepared) -> f32 {
    let sf = sum_s as f64;
    let num = dot as f64 - p.sum_t * sf * p.inv_n;
    let var_s = (sum_sq as f64 - sf * sf * p.inv_n).max(0.0);
    let den = (p.var_t * var_s).sqrt();
    if den > 1e-12 {
        (num / den) as f32
    } else {
        0.0f32
    }
}

/// 处理一个模板的第 ci 个行块（可与其他模板/行块并发：各自只写 scores 的不重叠区间）
unsafe fn run_chunk(src: &[u8], sw: usize, job: &Job, ci: usize) {
    let p = &job.p;
    let ow = p.ow;
    let rows_per_chunk = CHUNK_ROWS;
    let ly0 = ci * rows_per_chunk;
    if ly0 >= p.oh {
        return;
    }
    let rows = rows_per_chunk.min(p.oh - ly0);
    let scores = std::slice::from_raw_parts_mut(job.scores_ptr.add(ly0 * ow), rows * ow);

    let x1 = p.x1;
    let y1 = p.y1;
    let width = p.width;
    let tw = p.tw;
    let th = p.th;

    let kind = job.kind;

    // 该行块起点的列和初始化
    let mut colsum = vec![0i64; width];
    let mut colsq = vec![0i64; width];
    let ytop0 = y1 + ly0;
    let mut yy = 0usize;
    while yy < th {
        let base = (ytop0 + yy) * sw + x1;
        let row = &src[base..base + width];
        for (i, &v) in row.iter().enumerate() {
            let vf = v as i64;
            colsum[i] += vf;
            colsq[i] += vf * vf;
        }
        yy += 1;
    }

    let tpl_ptr = p.tpl_i16.as_ptr();
    let tpl_i8_ptr = p.tpl_i8.as_ptr();
    let tw_pad = p.tw_pad;
    let tail_start = (tw / 64) * 64;
    let safe_base = x1 + tail_start + 64;

    for r in 0..rows {
        let ly = ly0 + r;
        if r > 0 {
            let old_base = (y1 + ly - 1) * sw + x1;
            let new_base = old_base + th * sw;
            let old_row = &src[old_base..old_base + width];
            let new_row = &src[new_base..new_base + width];
            for i in 0..width {
                let vo = old_row[i] as i64;
                let vn = new_row[i] as i64;
                colsum[i] += vn - vo;
                colsq[i] += vn * vn - vo * vo;
            }
        }
        let mut sum_s: i64 = 0;
        let mut sum_sq: i64 = 0;
        let mut i = 0usize;
        while i < tw {
            sum_s += colsum[i];
            sum_sq += colsq[i];
            i += 1;
        }
        let y_abs = y1 + ly;
        let out_row = &mut scores[r * ow..(r + 1) * ow];
        let mut lx = 0usize;
        while lx < ow {
            let sp = src.as_ptr().add(y_abs * sw + x1 + lx);
            let dot: i64 = if kind == 2 {
                #[cfg(target_arch = "x86_64")]
                {
                    let safe_full = lx + safe_base <= sw;
                    let dp = dot_window_avx512(sp, sw, tpl_i8_ptr, tw, tw_pad, th, safe_full);
                    128 * sum_s + dp
                }
                #[cfg(not(target_arch = "x86_64"))]
                {
                    dot_window_scalar(sp, sw, tpl_ptr, tw, th)
                }
            } else if kind == 1 {
                #[cfg(target_arch = "x86_64")]
                {
                    dot_window_avx2(sp, sw, tpl_ptr, tw, th)
                }
                #[cfg(not(target_arch = "x86_64"))]
                {
                    dot_window_scalar(sp, sw, tpl_ptr, tw, th)
                }
            } else {
                dot_window_scalar(sp, sw, tpl_ptr, tw, th)
            };
            out_row[lx] = score_of(dot, sum_s, sum_sq, p);
            if lx + 1 < ow {
                let out_i = colsum[lx];
                let in_i = colsum[lx + tw];
                sum_s += in_i - out_i;
                let out_q = colsq[lx];
                let in_q = colsq[lx + tw];
                sum_sq += in_q - out_q;
            }
            lx += 1;
        }
    }
}

/// NMS：与原 Python 实现同样的循环（取最大 -> 记录 -> 屏蔽周边 -> 直到低于阈值或达到 max_cnt）
unsafe fn run_nms(job: &mut Job) -> usize {
    let p = &job.p;
    let ow = p.ow;
    let oh = p.oh;
    let tw = p.tw;
    let th = p.th;
    let cw = p.width as i32;
    let ch = p.height as i32;
    let stride = job.stride;
    let out = std::slice::from_raw_parts_mut(job.out_ptr, stride * 3);
    let scores = std::slice::from_raw_parts_mut(job.scores_ptr, ow * oh);

    let mut count = 0usize;
    loop {
        let mut max_val = f32::NEG_INFINITY;
        let mut max_idx = 0usize;
        for (i, &v) in scores.iter().enumerate() {
            if v > max_val {
                max_val = v;
                max_idx = i;
            }
        }
        if !(max_val as f64 >= p.threshold) {
            break;
        }
        let lx = (max_idx % ow) as i32;
        let ly = (max_idx / ow) as i32;
        if count < stride {
            let base = count * 3;
            out[base] = (p.x1 as i32 + lx) as f32;
            out[base + 1] = (p.y1 as i32 + ly) as f32;
            out[base + 2] = max_val;
        }
        count += 1;
        if p.max_cnt > 0 && count as i32 >= p.max_cnt {
            break;
        }
        let bx1 = (lx - tw as i32 + 1).max(0);
        let bx2 = ((lx + tw as i32 - 1).min(cw)).min(ow as i32);
        let by1 = (ly - th as i32 + 1).max(0);
        let by2 = ((ly + th as i32 - 1).min(ch)).min(oh as i32);
        let mut yy = by1;
        while yy < by2 {
            let row_base = yy as usize * ow;
            let mut xx = bx1;
            while xx < bx2 {
                scores[row_base + xx as usize] = NMS_MARK;
                xx += 1;
            }
            yy += 1;
        }
    }
    count
}

/// 批量匹配入口（ctypes 调用）。
///
/// 参数：
///   src/sw/sh        : 单通道 uint8 源图（C 连续）
///   tpls/n           : JvTemplate 数组
///   out/stride       : f32 输出缓冲，每个模板占 stride*3 个 float（left, top, score）
///   out_counts       : 每个模板实际命中总数（可能大于 stride，调用方据此扩大 stride 重试）
/// 返回：0 成功，-1 参数非法，-2 内部 panic
#[no_mangle]
pub unsafe extern "C" fn jv_match_many(
    src: *const u8,
    sw: i32,
    sh: i32,
    tpls: *const JvTemplate,
    n: i32,
    out: *mut f32,
    stride: i32,
    out_counts: *mut i32,
) -> i32 {
    if src.is_null()
        || tpls.is_null()
        || out.is_null()
        || out_counts.is_null()
        || sw <= 0
        || sh <= 0
        || n <= 0
        || stride <= 0
    {
        return -1;
    }
    let sw = sw as usize;
    let sh = sh as usize;
    let n = n as usize;
    let kind = detect_kind();
    let stride = stride as usize;
    let src_slice = std::slice::from_raw_parts(src, sw * sh);
    let tpl_slice = std::slice::from_raw_parts(tpls, n);

    let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        // 1) 预处理每个模板（统计、模板数组、ROI、得分缓冲）
        let mut jobs: Vec<Job> = Vec::with_capacity(n);
        let mut score_bufs: Vec<Vec<f32>> = Vec::with_capacity(n);
        let mut valid: Vec<bool> = vec![false; n];
        for ti in 0..n {
            let t = &tpl_slice[ti];
            let base_out = out.add(ti * stride * 3);
            *out_counts.add(ti) = 0;
            if t.data.is_null() || t.w <= 0 || t.h <= 0 || t.threshold > 1.0001 {
                score_bufs.push(Vec::new());
                jobs.push(Job {
                    p: Prepared {
                        tw: 0, th: 0, x1: 0, y1: 0, width: 0, height: 0, ow: 0, oh: 0,
                        sum_t: 0.0, var_t: 0.0, inv_n: 1.0,
                        tpl_i16: Vec::new(), tpl_i8: Vec::new(), tw_pad: 0,
                        threshold: 0.0, max_cnt: 0,
                    },
                    scores_ptr: std::ptr::null_mut(),
                    out_ptr: base_out,
                    stride,
                    kind,
                });
                continue;
            }
            let tw = t.w as usize;
            let th = t.h as usize;
            if tw > sw || th > sh {
                score_bufs.push(Vec::new());
                jobs.push(Job {
                    p: Prepared {
                        tw: 0, th: 0, x1: 0, y1: 0, width: 0, height: 0, ow: 0, oh: 0,
                        sum_t: 0.0, var_t: 0.0, inv_n: 1.0,
                        tpl_i16: Vec::new(), tpl_i8: Vec::new(), tw_pad: 0,
                        threshold: 0.0, max_cnt: 0,
                    },
                    scores_ptr: std::ptr::null_mut(),
                    out_ptr: base_out,
                    stride,
                    kind,
                });
                continue;
            }
            let tpl = std::slice::from_raw_parts(t.data, tw * th);
            let (x1, y1, x2, y2) = resolve_roi(sw, sh, t);
            let ow = x2 - x1 - tw + 1;
            let oh = y2 - y1 - th + 1;
            let npx = (tw * th) as f64;
            let mut sum_t = 0f64;
            let mut sum_t2 = 0f64;
            let tw_pad = (tw + 63) / 64 * 64;
            let mut tpl_i16: Vec<i16> = Vec::with_capacity(tw * th);
            let mut tpl_i8: Vec<i8> = vec![0i8; tw_pad * th];
            for j in 0..th {
                let row = &tpl[j * tw..(j + 1) * tw];
                for (i, &v) in row.iter().enumerate() {
                    let vf = v as f64;
                    sum_t += vf;
                    sum_t2 += vf * vf;
                    tpl_i16.push(v as i16);
                    tpl_i8[j * tw_pad + i] = (v as i32 - 128) as i8;
                }
            }
            let inv_n = 1.0 / npx;
            let var_t = (sum_t2 - sum_t * sum_t * inv_n).max(0.0);
            let p = Prepared {
                tw, th, x1, y1,
                width: x2 - x1,
                height: y2 - y1,
                ow, oh,
                sum_t, var_t, inv_n,
                tpl_i16, tpl_i8, tw_pad,
                threshold: t.threshold,
                max_cnt: t.max_cnt,
            };
            let mut buf = vec![0f32; ow * oh];
            let scores_ptr: *mut f32 = buf.as_mut_ptr();
            score_bufs.push(buf);
            valid[ti] = true;
            jobs.push(Job {
                p,
                scores_ptr,
                out_ptr: base_out,
                stride,
                kind,
            });
        }

        // 2) 打平任务：每个模板的每个行块一个任务，统一交给线程池
        let mut tasks: Vec<(usize, usize)> = Vec::new();
        for (ti, job) in jobs.iter().enumerate() {
            if !valid[ti] || job.p.oh == 0 || job.p.ow == 0 {
                continue;
            }
            let n_chunks = (job.p.oh + CHUNK_ROWS - 1) / CHUNK_ROWS;
            for ci in 0..n_chunks {
                tasks.push((ti, ci));
            }
        }
        if !tasks.is_empty() {
            pool().install(|| {
                tasks.par_iter().for_each(|&(ti, ci)| {
                    let job = &jobs[ti];
                    unsafe { run_chunk(src_slice, sw, job, ci) };
                });
            });
        }

        // 3) 每个模板做 NMS 并写回结果
        for ti in 0..n {
            if !valid[ti] {
                continue;
            }
            let cnt = run_nms(&mut jobs[ti]);
            *out_counts.add(ti) = cnt as i32;
        }
        // 保持得分缓冲存活到全部任务结束
        drop(score_bufs);
    }));

    if result.is_err() {
        return -2;
    }
    0
}
