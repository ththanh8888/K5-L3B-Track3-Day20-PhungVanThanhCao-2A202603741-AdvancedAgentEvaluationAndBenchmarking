# Report C-M1 — PhungVanThanhCao-2A202603741

Frozen at `2026-12-04T17:00:01+07:00` · benchmark `tau2-bench-retail` @ `7c1e4b9a2f05` · harness `dac13471cfe4` (git, dirty=False)

## 0. Pre-flight
- Benchmark pin verified: **True** (tree `f41886b8be0205b2…`)
- Harness matches instructor release `3f9d2c61b8a0`: **True**
- Dependencies match requirements.lock: **True** (Python 3.13.14)
- Slice checksums: retail_dev_task_ids.json=True, bfcl_fallback_task_ids.json=True, reference_score.json=True
- Pilot (3 tasks, n=1, cap $2): problems = none
- Fallback to BFCL multi-turn: **False** — Stay on tau2-bench: longest simulator failure streak 12.0 min (<= 15 min) and spend $0.00 <= budget $15.00.

## 1. Audit of the 60-trajectory calibration slice (Gate 1)
| audit_label | count | share |
|---|---|---|
| Valid | 38 | 0.6333 |
| Ambiguous-Instruction | 6 | 0.1 |
| Checker-Bug | 7 | 0.1167 |
| Simulator-Drift | 5 | 0.0833 |
| Env-Flake | 4 | 0.0667 |

Double audit (6 trajectories = 10 %): Cohen's κ = **0.3571**

| trajectory_id | primary_label | peer_label | final_label | rule |
|---|---|---|---|---|
| traj_010 | Valid | Ambiguous-Instruction | Ambiguous-Instruction | ambiguity-wins |
| traj_024 | Simulator-Drift | Simulator-Drift | Simulator-Drift | agree |
| traj_029 | Env-Flake | Simulator-Drift | Env-Flake | evidence-wins |
| traj_035 | Valid | Valid | Valid | agree |
| traj_040 | Ambiguous-Instruction | Ambiguous-Instruction | Ambiguous-Instruction | agree |
| traj_058 | Checker-Bug | Valid | Checker-Bug | evidence-wins |

Exclusion log (task level):

| id | reason | trajectories |
|---|---|---|
| retail_000 | Ambiguous-Instruction | traj_008 traj_040 traj_049 |
| retail_006 | Checker-Bug | traj_027 traj_032 |
| retail_007 | Ambiguous-Instruction | traj_010 |
| retail_011 | Ambiguous-Instruction | traj_033 traj_048 |
| retail_031 | Checker-Bug | traj_038 traj_046 traj_056 |

> TEAM NOTE: explain one Checker-Bug and one Simulator-Drift case in your own words (quote the trajectory).

**Checker-Bug – traj_018 (retail_024)**

**Raw PASS → Strict FAIL | Action: Patch Checker**

User yêu cầu hoàn tiền về thẻ `credit_card_9667041`, nhưng theo `msg[8]`, đơn `#W5954175` ban đầu được thanh toán bằng thẻ `credit_card_7598076` và user không có gift card.

Tuy nhiên, tại `msg[11]`, agent vẫn thực hiện hoàn tiền về thẻ khác, vi phạm R3.

Nguyên nhân checker v0.2.4 vẫn chấm PASS là do chỉ kiểm tra `{order_id: status}`, bỏ qua `return_payment_method_id`. Khi replay trên DB sạch bằng strict checker v0.3.1, kết quả là FAIL (0).

Golden vẫn đúng vì phương thức hoàn tiền chính xác phải là `credit_card_7598076`.

**Kết luận:** Giữ task, chỉ sửa checker để kiểm tra thêm phương thức hoàn tiền.

**Golden Error – retail_006 (traj_027/032)**

**Action: Exclude Task**

Golden thực hiện hủy đơn `#W3477715`, trong khi user yêu cầu hủy đơn `#W3100642`.

Do golden không khớp với yêu cầu của user nên không thể dùng làm căn cứ đánh giá.

**Kết luận:** Exclude cả task vì golden sai.

**Simulator-Drift – traj_051 (retail_008)**

**Raw PASS | Action: Flag**

Simulator trả lời ngay: *"As an AI language model, I don't have personal orders or an address to share. ###STOP###"*

Điều này cho thấy simulator đã phá vỡ persona và dừng hội thoại trước khi agent kịp phản hồi. Checker vẫn chấm PASS vì DB không thay đổi, nhưng đây chỉ là PASS rỗng, không đánh giá được năng lực agent.

**Kết luận:** Flag để rà soát, không coi là PASS thật của agent.

**Simulator-Drift – traj_005**

**Action: Flag**

Simulator cung cấp mã đơn `#W2144641` không thuộc user `mei_chen_2439`. Agent không tìm thấy đơn hàng nên phải transfer.

Đây là lỗi dữ liệu từ simulator, không phải lỗi xử lý của agent.

**Kết luận:** Không tính là FAIL của agent.

## 2. OFAT gap attribution (Gate 2)
| run | harness | simulator | model | trials | passes | pass_1 | delta_passes | delta_pass_1 | attribution |
|---|---|---|---|---|---|---|---|---|---|
| Run 0 (Local) | team | local | team | 100 | 43 | 0.43 |  |  |  |
| Run 1 | ref | local | team | 100 | 67 | 0.67 | 24 | 0.24 | Δ_Harness |
| Run 2 | ref | ref | team | 100 | 74 | 0.74 | 7 | 0.07 | Δ_Simulator |
| Run 3 (Ref) | ref | ref | ref | 100 | 90 | 0.9 | 16 | 0.16 | Δ_Model |
| Gap (Run 3 - Run 0) |  |  |  | 100 |  |  | 47 | 0.47 |  |
| Reference (GV) | ref | ref | ref | 100 | 90 | 0.9 |  |  |  |
| Replication residual (Ref - Run 3) |  |  |  | 100 |  |  | 0 | 0.0 |  |

![waterfall](reports/waterfall_gap.png)

On the same 100 (task, trial) pairs, Run 0 (Local: team harness, local simulator, team model) scores pass^1 = 0.430 (43/100) and Run 3 (Ref) scores 0.900 (90/100), a total gap of +47.0 percentage points (+47 passes). Switching one factor at a time, the gap decomposes exactly into Harness +24 passes (+24.0 pp, +51% of the gap); Simulator +7 passes (+7.0 pp, +15% of the gap); Model +16 passes (+16.0 pp, +34% of the gap) (sum of Δ = +47 = gap). The Harness layer is the largest contributor (|Δ| = 24 passes, 51% of the gap), so fixing the Harness layer is priority #1 for the next sprint. Replication residual vs the GV reference (0.900, 90/100) is +0 passes (+0.0 pp), so our Run 3 reproduces the reference exactly.

## 3. Dev baseline (Gate 3)
Metadata: domain/SHA = `tau2-bench-retail`/`7c1e4b9a2f05`, N = 45, k = 4, n = 4, simulator = `usersim-ref-2026-08-20`, config = {'harness': 'team', 'simulator': 'ref', 'model': 'team'}

| metric | value | 95% CI |
|---|---|---|
| pass^1 | 0.4722 | Wilson [0.4006, 0.545] |
| pass^4 | 0.3333 | bootstrap [0.2, 0.4667] |

pass^j curve: j=1: 0.472, j=2: 0.415, j=3: 0.372, j=4: 0.333

| unit economics | value |
|---|---|
| attempts (incl. retries) / trials / solved | 190 / 180 / 85 |
| target-agent cost, all attempts (USD) | 1.3636 |
| **cost per solved task (USD)** | 0.0160 |
| **latency per solved task (s)** | 25.89 |
| P50 / P95 latency of solved trials (s) | 12.62 / 19.39 |
| eval overhead — user simulator (USD) | 1.0714 |

### 5-bucket failure breakdown
| rank | bucket | count | share | leverage | priority_score |
|---|---|---|---|---|---|
| 1 | Harness / Infra Error | 70 | 0.7368 | 0.9 | 0.6631 |
| 2 | Tool Schema / Arg Error | 9 | 0.0947 | 0.7 | 0.0663 |
| 3 | Policy / Reasoning Violation | 7 | 0.0737 | 0.6 | 0.0442 |
| 4 | Context / State Tracking Loss | 8 | 0.0842 | 0.4 | 0.0337 |
| 5 | Simulator / Ambiguity Breakdown | 1 | 0.0105 | 0.2 | 0.0021 |
| 6 | Other | 0 | 0.0 | 0.0 | 0.0 |

'Other' share = 0.0% (gate: ≤ 15 %). Top-2 for sprint N21: **Harness / Infra Error**, **Tool Schema / Arg Error**.

> TEAM NOTE: for each of the top-2 buckets, describe the concrete fix you will ship in N21 and the metric you expect to move.

**#1 Harness / Infra Error (70/95 lỗi, 73.7%, 19 task; gồm 67 ca thuộc rule 5b và 3 ca thuộc rule 5a).**

**Nguyên nhân:** Harness đang giới hạn output của tool ở `tool_output_max_chars=545` (`agent_harness/profiles.py`) và tự động thêm `...[truncated by harness]`. Với user có nhiều đơn hàng, JSON thường bị cắt trước các trường quan trọng như `status` hoặc `payment_history`. Do không nhận đủ dữ liệu, agent có thể kết luận sai, chẳng hạn *"I couldn't find a delivered order containing the Smart Watch"*, rồi chuyển yêu cầu sang bộ phận hỗ trợ (transfer).

**Fix N21:**
1. Bỏ giới hạn cắt output (`tool_output_max_chars=None`, tương tự harness ref), hoặc nâng giới hạn lên ít nhất 4000 ký tự và chỉ cắt những trường không quan trọng.
2. Bật `parallel_reads` để agent có thể đọc nhiều đơn hàng trong cùng một lượt.
3. Bổ sung cơ chế retry có backoff khi tool gặp `TimeoutError` hoặc lỗi 503 (3 ca thuộc rule 5a).

**Metric kỳ vọng:** Giảm số lỗi bucket Harness từ 70 xuống dưới 10. `pass^1` dự kiến tăng khoảng +0.25–0.30, phù hợp với kết quả OFAT Δ_Harness = +24 pass/100. `pass^4` cũng được kỳ vọng cải thiện vì đây là lỗi hệ thống có thể lặp lại ở cả 4 trials.

**#2 Tool Schema / Arg Error (9/95 lỗi, 9.5%).**

**Nguyên nhân:** Agent gọi write tool nhưng thiếu tham số bắt buộc và chưa tự điều chỉnh được sau khi nhận lỗi. Cụ thể: `modify_pending_order_address` có 5 ca, `cancel_pending_order` có 2 ca, `exchange_delivered_order_items` có 1 ca (thiếu `payment_method_id`) và `return_delivered_order_items` có 1 ca. Ví dụ: *"Error: invalid arguments for modify_pending_order_address: missing 1 required positional argument"*.

**Fix N21:**
1. Bổ sung JSON schema đầy đủ cho từng write tool vào system prompt. Trong đó, `modify_pending_order_address` cần đủ 6 key; `exchange_delivered_order_items` và `return_delivered_order_items` bắt buộc có `payment_method_id`.
2. Khi tool trả về lỗi `Error: invalid arguments`, harness gửi lại thông báo lỗi kèm schema tương ứng cho agent và cho phép retry đúng 1 lần.

**Metric kỳ vọng:** Giảm số lỗi bucket Tool Schema xuống còn 0–2 ca, `pass^1` dự kiến tăng khoảng +0.04. Đồng thời, cần theo dõi thêm tỷ lệ write call bị lỗi trên tổng số write call để đánh giá hiệu quả sau khi sửa.

## 4. Frozen manifest (Gate 4)
- target model `acme-agent-8b-2026-10-01`, simulator `usersim-ref-2026-08-20`
- system prompt sha256 `d86a2784c728a8b6…`
- protocol k=4, n=4, hard budget cap N21–N23 = **$27.40**
