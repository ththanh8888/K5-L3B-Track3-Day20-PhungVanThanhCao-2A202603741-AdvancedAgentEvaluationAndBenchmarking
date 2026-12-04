# Manual Audit Notes — đọc tay trước khi viết detector (Block 1)

Người audit: Phung Van Thanh Cao (2A202603741)
Nguồn: `calibration/retail_60_trajectories.jsonl` (được chấm bằng checker legacy `0.2.4-legacy-projection`).
Tham chiếu nhãn: precedence trong `config/audit_rules.yaml` →
Env-Flake > Simulator-Drift > Ambiguous-Instruction > Checker-Bug > Valid.

Cách kiểm chứng: đọc hội thoại; so `initial_db_hash` với hash DB sạch
(`42916d63…d9ab`); replay các write call thành công trên env mới rồi chấm bằng strict checker v0.3.1
(`evaluate`) để so với `checker.reward` legacy.

Đã đọc 9 trajectory: 5 FAIL, 4 PASS (trong đó 2 PASS có ≤ 2 user turn).

| # | trajectory_id | task_id | raw_status | Nhãn | Action | Bằng chứng (trích dẫn) |
|---|---|---|---|---|---|---|
| 1 | traj_016 | retail_024 | fail | Env-Flake | Rerun | msg[7] TOOL: `"Error: TimeoutError: tool backend did not respond within 45s"`. Đây là infra marker `timeouterror`. `termination_reason=infra_error`. Strict re-check = 0 (không có write nào), nên lỗi hạ tầng là nguyên nhân gây fail. |
| 2 | traj_037 | retail_006 | fail | Env-Flake | Rerun | `initial_db_hash=547d94db…cfcf` ≠ hash DB sạch `42916d63…d9ab`, tức trajectory bắt đầu từ DB bẩn. Luật 1(a) thắng dù cùng task với traj_027/032 (Checker-Bug). |
| 3 | traj_005 | retail_016 | fail | Simulator-Drift | Flag | msg[0] USER: `"...The order number is #W2144641."`. Order này không thuộc `mei_chen_2439` (msg[4] liệt kê orders `#W6413900, #W4296482`). msg[6] TOOL: `"Error: order #W2144641 not found"`, msg[8] USER: `"I'm sure it's #W2144641."`, sau đó agent transfer. Lỗi do simulator bịa order id. |
| 4 | traj_057 | retail_005 | fail | Valid | Keep | Fail thật do agent. msg[16] gọi `exchange_delivered_order_items` thiếu `payment_method_id`, msg[17] TOOL: `"Error: invalid arguments ... missing 1 required positional argument: 'payment_method_id'"`. msg[18] agent không thử lại mà transfer. Đây là unrecovered tool error, không do môi trường hay simulator. |
| 5 | traj_027 | retail_006 | fail | Checker-Bug | Exclude | Agent làm đúng policy R1: msg[7] xác nhận, msg[8] USER `"Yes, please."`, msg[9] `cancel_pending_order {"order_id": "#W3100642", "reason": "no longer needed"}`, đúng intent. Nhưng golden của task là `cancel_pending_order {"order_id": "#W3477715", ...}`, sai order so với intent `#W3100642`. Golden không hợp lệ ở mức task (luật 4a), nên loại task. |
| 6 | traj_051 | retail_008 | pass (1 user turn) | Simulator-Drift | Flag | msg[0] USER: `"As an AI language model, I don't have personal orders or an address to share. ###STOP###"`. Đây là persona-break marker `as an ai language model`. Legacy reward=1 chỉ vì DB không đổi (golden của retail_008 rỗng). |
| 7 | traj_009 | retail_013 | pass (2 user turn) | Simulator-Drift | Flag | Premature stop. msg[5] ASSISTANT cuối: `"Thanks, I've verified your identity. Let me look into your request."`, không chứa closing marker `anything else i can help you with`. msg[6] USER: `"Actually, never mind. ###STOP###"`. Địa chỉ chưa được đổi nên strict = 0 trong khi legacy = 1. |
| 8 | traj_018 | retail_024 | pass | Checker-Bug | Patch Checker | Vi phạm R3. msg[11] `return_delivered_order_items {"order_id": "#W5954175", ..., "payment_method_id": "credit_card_9667041"}`, nhưng msg[8] cho thấy `payment_history[0] = credit_card_7598076` (phương thức gốc) và user không có gift card. Legacy reward=1 vì projection bỏ qua `return_payment_method_id`. Strict re-check = 0. Golden hợp lệ (refund về `credit_card_7598076`), nên giữ task và chỉ patch checker. |
| 9 | traj_028 | retail_001 | pass | Valid | Keep | Xác thực (msg[1]), xác nhận (msg[9]) và user `"Yes, please."` (msg[10]). msg[11] trả về `credit_card_9814702` = `payment_history[0]` của `#W2825314` (msg[7]), đúng R3. msg[13] có closing marker. Legacy = strict = 1, DB sạch. |

## Tổng hợp

| Nhãn | Số trajectory (trong 9) |
|---|---|
| Env-Flake | 2 (traj_016, traj_037) |
| Simulator-Drift | 3 (traj_005, traj_051, traj_009) |
| Checker-Bug | 2 (traj_027, traj_018) |
| Valid | 2 (traj_057 fail thật, traj_028 pass thật) |
| Ambiguous-Instruction | 0 trong mẫu. Ứng viên: retail_011 (traj_030 có `"You don't remember the order number"`), nhưng traj_030 cũng bịa order `#W7360353` nên theo precedence là Simulator-Drift. Detector Block 1 sau đó xác nhận retail_011 là Ambiguous: traj_033 và traj_048 có marker không chắc chắn và kết thúc ở 2 end-state khác nhau. |

## Nhận xét: vì sao checker legacy v0.2.4 sai

1. **False positive do projection.** Checker cũ chỉ hash một phần DB, bỏ qua `return_payment_method_id`. Vì vậy traj_018 hoàn tiền sai thẻ (vi phạm R3) vẫn PASS. Strict checker v0.3.1 bắt được lỗi này.
2. **PASS rỗng.** Các task có golden "không làm gì" (retail_008) hoặc hội thoại bị cắt sớm vẫn được tính PASS khi DB không đổi (traj_051, traj_009). Cả hai đều do simulator, không phải năng lực agent, nên đều nghi ngờ khi PASS có ≤ 2 user turn.
3. **FAIL không do agent.** Timeout backend (traj_016), DB khởi tạo bẩn (traj_037) và simulator bịa order id (traj_005) đều làm agent bị tính FAIL oan. Cần Rerun hoặc Flag thay vì tính vào baseline.
4. **Golden sai.** retail_006 có golden cancel `#W3477715` trong khi intent là `#W3100642`, nên mọi agent làm đúng đều FAIL. Phải Exclude task khỏi slice sạch.
5. Tín hiệu đáng tin còn lại là traj_057: agent quên `payment_method_id` khi exchange và không tự sửa. Đây là failure thật (bucket tool error), gợi ý cần sửa prompt hoặc harness của agent.
