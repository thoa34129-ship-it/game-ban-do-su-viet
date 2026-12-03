# Dữ liệu nội dung – Bản đồ Sử Việt

Thư mục này chứa toàn bộ nội dung lịch sử của trò chơi. Đây là nguồn gốc duy nhất: máy chủ nạp dữ liệu từ đây khi khởi động (seed), còn trò chơi dùng bản đóng gói `game/assets/data/content_bundle.json` sinh ra từ đây.

## Cấu trúc

| Tệp | Nội dung |
|---|---|
| `sources.json` | Danh mục nguồn tham khảo (`{"schema_version": 1, "sources": [...]}`) |
| `characters.json` | Nhân vật lịch sử dùng chung cho các chương |
| `chapters/*.json` | Mỗi tệp một chương: `{"schema_version": 1, "chapter": {...}}` |
| `map/vietnam_map.json` | Hình học bản đồ (đất liền, đảo, Hoàng Sa, Trường Sa, nhãn, phép chiếu) |
| `images.json` | Ảnh Wikimedia Commons của game (chân dung, tư liệu, ảnh nền) kèm tác giả, giấy phép, liên kết; tệp ảnh ở `game/assets/img/`, tải bằng `game/tools/fetch_images.py`; ảnh chưa rõ giấy phép (`license: "unknown"`) được ghi nguồn riêng và gỡ hết bằng `game/tools/remove_unclear_images.py`; xem cấu trúc trong `schema/content.schema.json` |
| `schema/content.schema.json` | JSON Schema sinh tự động – **không sửa tay** |
| `validate.py`, `build_schema.py`, `build_bundle.py` | Công cụ dòng lệnh |

Mọi chuỗi phải ở dạng Unicode NFC, tiếng Việt có dấu đầy đủ. Không có giá trị mặc định ngầm: mọi khóa đều phải có mặt; giá trị không biết thì ghi `null` (với trường cho phép), danh sách rỗng thì ghi `[]`.

## Các trường chính

**Nguồn** (`sources.json`): `id`, `kind` (`primary` | `scholarly` | `textbook` | `web`), `title`, `author`, `publisher` (hoặc `null`), `year` (hoặc `null`), `url` (hoặc `null`, nếu có phải bắt đầu bằng `https://`), `note` (hoặc `null`). Không bao giờ đoán thông tin xuất bản: chưa chắc thì ghi `null` và nói rõ trong `note`.

**Nhân vật** (`characters.json`): `id`, `name`, `alt_names` (danh sách), `title`, `lifespan` (hoặc `null` nếu không chắc), `bio`.

**Chương**: `id`, `order` (1..N, không trùng), `title`, `subtitle`, `period_label`, `start_year`, `end_year`, `intro`, `locations`, `events`, `questions`.

**Địa điểm**: `id`, `order`, `name`, `lon`, `lat`, `map_offset` (`[dx, dy]` theo pixel, mỗi giá trị trong [-60, 60]; ghi `[0, 0]` nếu không lệch), `description`, `unlock_requires` (các địa điểm phải xong trước), `npc` (`{name, title}`, thêm `appearance` tùy chọn để mô tả chân dung vẽ bằng mã – xem định nghĩa `npcAppearance` trong `schema/content.schema.json`), `dialogue` (1–12 câu `{speaker, text}`), `documents` (1–2 tư liệu `{title, body, source_refs}`), `fragment` (`{id, name, description}`).

**Sự kiện**: `id`, `revealed_by_location_id` (địa điểm hé lộ sự kiện), `location_id` (nơi xảy ra, hoặc `null`), `year`, `sort_key` (= `year*100 + thứ tự`, 0–99), `date_label`, `title`, `summary`, `character_ids`, `in_timeline`, `sources` (≥2 trích dẫn), `source_note`, `verified`.

**Câu hỏi**: `id`, `location_id` (hoặc `null` = câu ôn tập, không tính điểm), `event_id` (hoặc `null`), `type` (`mcq` có đúng 4 phương án, `answer` là chỉ số; `order` có 3–5 phương án, `answer` là thứ tự đúng các chỉ số), `prompt`, `options`, `answer`, `hint`, `explanation`, `difficulty` (1–3), `position` (thứ tự trong địa điểm, 0–20). Các phương án phải khác nhau.

Giới hạn độ dài của từng trường nằm trong `backend/app/content/limits.py`.

## Quy tắc trích dẫn

- Mỗi sự kiện phải trích **ít nhất 2 nguồn khác nhau không thuộc loại `web`** (Toàn thư, Cương mục, Việt sử lược, Lam Sơn thực lục, Bình Ngô đại cáo, Lịch sử Việt Nam 15 tập, Đại cương LSVN, SGK Lịch sử và Địa lí 6/7). Wikipedia (`wiki_vi`) chỉ là tham khảo thêm, không được tính.
- Mỗi trích dẫn là `{"source_id": "...", "locator": "..."}`. `locator` ghi vị trí trong sách, ví dụ `Bản kỷ, quyển V`, `Tiền biên, quyển 5`, `Phần Lịch sử, bài về ...`. Với `wiki_vi`, `locator` là URL bài viết.
- **Không bao giờ bịa số trang hay nguồn.** Khi chưa mở sách in, chỉ ghi đến cấp quyển/phần; người kiểm chứng sẽ bổ sung trang/tờ (ví dụ `Bản kỷ, quyển V, tờ 50a` hoặc `tr. 112`).
- Đối thoại và tư liệu trong trò chơi là lời diễn ý của nhóm, không chép nguyên văn bản dịch hiện đại.

## Kiểm chứng: `verified` và `source_note`

- Khi soạn, mỗi sự kiện để `"verified": false`. Kiểm tra sơ bộ năm, người, nơi bằng tra cứu trên mạng và ghi 1–2 URL vào `source_note`, ví dụ: `Đối chiếu sơ bộ (web): https://vi.wikipedia.org/wiki/...; ... – chưa đối chiếu bản in.`
- Chỉ đặt `"verified": true` sau khi **đọc từng nguồn tại đúng vị trí trích dẫn** và đối chiếu năm, địa điểm, nhân vật và nội dung tóm tắt. Có thể dùng bản in, bản chụp hoặc bản số hóa ghi rõ ấn bản. Ghi người hoặc công cụ thực hiện, ngày đối chiếu, đường dẫn và khác biệt giữa nguồn (nếu có) trong `source_note`. Sự kiện `verified: true` mà `source_note` trống sẽ bị báo lỗi.
- Trò chơi hiển thị nhãn "Đang kiểm chứng" cho các sự kiện chưa được kiểm chứng.

## Lệnh (chạy từ thư mục gốc của dự án)

```powershell
# Kiểm tra dữ liệu (lỗi -> mã thoát 1; cảnh báo W-UNVERIFIED là bình thường khi chưa kiểm chứng)
python data\validate.py
# Bắt buộc trước khi nộp bản cuối: cảnh báo cũng tính là lỗi
python data\validate.py --strict
# Sinh lại JSON Schema sau khi sửa limits.py (--check: báo lỗi nếu tệp đã cũ)
python data\build_schema.py
python data\build_schema.py --check
# Đóng gói nội dung cho trò chơi (bắt buộc chạy lại sau MỌI thay đổi dữ liệu)
python data\build_bundle.py
```

Dùng Python của môi trường ảo dự án (`.venv\Scripts\python.exe`). `build_bundle.py` từ chối ghi tệp nếu dữ liệu còn lỗi.

## Bản đồ

`map/vietnam_map.json` chứa đường viền đất liền đơn giản hóa từ Natural Earth (public domain), đi qua 15 điểm mốc (A Pa Chải, Lũng Cú, Móng Cái, …, Mũi Cà Mau), các đảo, hai quần đảo **Hoàng Sa** và **Trường Sa** với nhãn "(Việt Nam)", nhãn "Biển Đông" và phép chiếu `{K, lon0, lat0}`. Vị trí nút trên màn hình = phép chiếu của `(lon, lat)` cộng `map_offset`; `validate.py` kiểm tra các nút của một chương cách nhau ≥56 px và nằm cách đất liền ≤40 px. Nếu báo lỗi E-MAP, hãy chỉnh `map_offset`.
