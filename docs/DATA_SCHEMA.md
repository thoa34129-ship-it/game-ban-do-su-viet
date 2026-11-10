# Lược đồ dữ liệu nội dung (`/data`)

Nguồn gốc duy nhất của mọi giới hạn là `backend/app/content/limits.py`. JSON Schema `data/schema/content.schema.json` được sinh từ đó bằng `python data\build_schema.py` (không sửa tay; `--check` báo lỗi nếu đã cũ). Cùng một bộ quy tắc (`backend/app/content/validation.py`) chạy trong `data/validate.py`, `data/build_bundle.py`, seed khi khởi động, CRUD admin và import.

Quy ước chung:

- Mọi đối tượng có `additionalProperties: false` và **mọi khóa đều bắt buộc**. Trường "nullable" vẫn phải có mặt, ghi `null`; danh sách rỗng ghi `[]`. Ngoại lệ duy nhất: `npc.appearance` (tùy chọn, xem npcAppearance).
- `id`: chuỗi khớp `^[a-z0-9_]{3,64}$`, duy nhất toàn cục trong loại của nó (E-ID-UNIQUE).
- Mọi chuỗi ở dạng Unicode NFC (E-NFC). Độ dài tính theo ký tự.
- Tham chiếu nguồn `sourceRef` = `{source_id, locator}`.

## Các tệp

| Tệp | Nội dung gốc |
|---|---|
| `sources.json` | `{"schema_version": 1, "sources": [source…]}` |
| `characters.json` | `{"schema_version": 1, "characters": [character…]}` |
| `chapters/*.json` | `{"schema_version": 1, "chapter": chapter}` (đọc theo thứ tự tên tệp) |
| `map/vietnam_map.json` | Hình học bản đồ (xem mục Bản đồ) |
| Tệp import (admin) | `{"schema_version": 1, "chapter": chapter, "sources": [...], "characters": [...]}` |
| `images.json` (tùy chọn) | `{"schema_version": 1, "images": [image \| imageUnclear…]}` – ảnh Wikimedia Commons của game và ảnh chưa rõ giấy phép (xem mục Ảnh) |

### source

| Trường | Kiểu | Ràng buộc |
|---|---|---|
| `id` | id | |
| `kind` | enum | `primary` \| `scholarly` \| `textbook` \| `web` (chỉ loại khác `web` được tính cho E-SOURCES) |
| `title` | string | `source.title` |
| `author` | string | `source.author` |
| `publisher` | string \| null | `source.publisher` |
| `year` | integer \| null | `year` |
| `url` | string \| null | `source.url`, phải bắt đầu bằng `https://` |
| `note` | string \| null | `source.note` |

### character

| Trường | Kiểu | Ràng buộc |
|---|---|---|
| `id` | id | |
| `name` | string | `character.name` |
| `alt_names` | string[] | số phần tử `character.alt_names`; mỗi phần tử `character.alt_name` |
| `title` | string | `character.title` |
| `lifespan` | string \| null | `character.lifespan` |
| `bio` | string | `character.bio` |

### chapter

| Trường | Kiểu | Ràng buộc |
|---|---|---|
| `id` | id | |
| `order` | integer | `chapter.order`; các chương phải là hoán vị của 1..N (E-CHRONO) |
| `title`, `subtitle`, `period_label`, `intro` | string | `chapter.title`, `chapter.subtitle`, `chapter.period_label`, `chapter.intro` |
| `start_year`, `end_year` | integer | `year`; `start_year ≤ end_year` (E-RANGE) |
| `locations` | location[] | 5–7 (E-COUNTS) |
| `events` | event[] | 6–12 (`limits.CHAPTER_EVENTS`, E-COUNTS) |
| `questions` | question[] | ≥5, có ≥1 câu `order` (E-COUNTS) |

### location

| Trường | Kiểu | Ràng buộc |
|---|---|---|
| `id` | id | |
| `order` | integer | thứ tự hiển thị (không giới hạn khoảng) |
| `name` | string | `location.name` |
| `lon`, `lat` | number | `lon`, `lat` |
| `map_offset` | [integer, integer] | đúng 2 phần tử, mỗi phần tử `map_offset` (pixel) |
| `description` | string | `location.description` |
| `unlock_requires` | id[] | `location.unlock_requires`; id địa điểm cùng chương |
| `npc` | `{name, title, appearance?}` | `npc.name`, `npc.title`; `appearance` tùy chọn (npcAppearance) |
| `dialogue` | `[{speaker, text}]` | `location.dialogue`; `dialogue.speaker`, `dialogue.text` |
| `documents` | `[{title, body, source_refs}]` | `location.documents`; `document.title`, `document.body`; `source_refs` theo `document.source_refs` |
| `fragment` | `{id, name, description}` | đúng một mảnh ghép; `fragment.name`, `fragment.description`; id không trùng id địa điểm |

### npcAppearance (tùy chọn)

Mô tả chân dung của nhân vật hư cấu (NPC) trong hội thoại. Game vẽ chân dung bằng mã (`game/ui/npc_portrait.py`, không dùng tệp ảnh nên không có vấn đề bản quyền); cùng giá trị này vẽ nhân vật NPC trên bản đồ (`game/ui/sprites.py`). Mọi khóa đều **tùy chọn**, không có khóa thừa; khóa thiếu (hoặc thiếu cả `appearance`, như tệp cũ) được suy ra từ tên và chức danh: "Cụ/Ông/Bà" → già, "Chị/Cô/Bà" → nữ, "Thầy đồ/nho" → nhà nho, "chài" → ngư dân, "lái/đò" → người chèo đò, "binh/lính" → binh lính… Giá trị lấy từ `limits.NPC_APPEARANCE` (E-SCHEMA trong tệp, E-LIMITS khi import/CSDL). Chi tiết nhỏ (màu da, nét mặt, sắc nền) cố định theo tên NPC.

| Khóa | Giá trị |
|---|---|
| `age` | `young` (trẻ), `adult` (trung niên), `old` (già) |
| `gender` | `male`, `female` (nữ không bao giờ có râu) |
| `headwear` | `none` (tóc búi nhỏ), `khan_dong` (khăn đen quấn tròn của nhà nho), `khan_van` (khăn vấn/mỏ quạ), `khan_quan` (khăn vải quấn đầu, màu theo `outfit_color`), `non_la` (nón lá), `non_chop` (nón chóp của lính), `bui_toc` (búi tóc, không khăn) |
| `hair` | `den` (đen), `muoi_tieu` (muối tiêu), `bac` (bạc) |
| `beard` | `none`, `ria` (ria mép), `chom` (chòm râu cằm), `dai` (râu dài) |
| `outfit` | `ao_nau` (áo nâu cổ chéo), `ao_ngan` (áo cánh ngắn), `ao_dai` (áo giao lĩnh rộng của nhà nho), `ao_giap` (giáp da nhẹ), `ao_tu_than` (áo tứ thân với yếm) |
| `outfit_color` | `nau`, `cham`, `den`, `xanh_reu`, `do_tram`, `vang_dat`, `trang_nga` |
| `accessory` | `none`, `gay` (gậy), `giao` (giáo), `kiem` (kiếm), `cung` (cung tên), `co` (cờ), `luoi` (lưới), `mai_cheo` (mái chèo), `riu` (rìu), `bo_cui` (bó củi), `bo_lua` (bó lúa), `gio` (giỏ), `am_tra` (ấm trà), `sach` (sách), `but_long` (bút lông), `tu_va` (tù và) |

Phụ kiện cũng chọn cảnh nền (sông nước, rừng núi, đồng lúa, phố thành, doanh trại). Nếu việc vẽ thất bại, game hiện lại hình chữ viết tắt cũ.

### event

| Trường | Kiểu | Ràng buộc |
|---|---|---|
| `id` | id | |
| `revealed_by_location_id` | id | địa điểm cùng chương hé lộ sự kiện (E-COVERAGE) |
| `location_id` | id \| null | nơi xảy ra (cùng chương) |
| `year` | integer | `year`; trong `[start_year − 5, end_year + 5]` của chương |
| `sort_key` | integer | `sort_key // 100 == year` |
| `date_label`, `title`, `summary` | string | `event.date_label`, `event.title`, `event.summary` |
| `character_ids` | id[] | `event.character_ids` |
| `in_timeline` | boolean | |
| `sources` | sourceRef[] | tệp: tối thiểu 2 (`minItems`), tối đa 10; API admin: `event.sources`; luôn cần ≥2 nguồn khác nhau không phải `web` |
| `source_note` | string | `event.source_note` |
| `verified` | boolean | chỉ `true` khi đã đối chiếu bản in; khi đó `source_note` không được trống |

### question

| Trường | Kiểu | Ràng buộc |
|---|---|---|
| `id` | id | |
| `location_id` | id \| null | `null` = câu ôn tập, không tính điểm; mỗi địa điểm có 1–2 câu |
| `event_id` | id \| null | sự kiện cùng chương |
| `type` | enum | `mcq` \| `order` |
| `prompt`, `hint`, `explanation` | string | `question.prompt`, `question.hint`, `question.explanation` |
| `options` | string[] | mỗi phương án `question.option`; `mcq` theo `question.options.mcq`, `order` theo `question.options.order`; các phương án khác nhau sau NFC + bỏ khoảng trắng |
| `answer` | integer \| integer[] | `mcq`: chỉ số trong `[0, n)`; `order`: hoán vị của `0..n−1` |
| `difficulty` | integer | `difficulty` |
| `position` | integer | `position` (thứ tự trong địa điểm) |

### sourceRef

| Trường | Kiểu | Ràng buộc |
|---|---|---|
| `source_id` | id | phải tồn tại trong `sources.json` |
| `locator` | string | `source_ref.locator`; cấp quyển/phần, không bịa số trang |

## Giới hạn (`limits.py`)

### Độ dài chuỗi (ký tự, min–max)

| Khóa | Giới hạn |
|---|---|
| `chapter.title` | 1–150 |
| `chapter.subtitle` | 0–200 |
| `chapter.period_label` | 1–50 |
| `chapter.intro` | 1–2000 |
| `location.name` | 1–100 |
| `location.description` | 1–1000 |
| `npc.name` | 1–100 |
| `npc.title` | 1–150 |
| `dialogue.speaker` | 1–100 |
| `dialogue.text` | 1–400 |
| `document.title` | 1–150 |
| `document.body` | 1–2000 |
| `fragment.name` | 1–100 |
| `fragment.description` | 1–400 |
| `event.date_label` | 1–60 |
| `event.title` | 1–150 |
| `event.summary` | 1–1200 |
| `event.source_note` | 0–600 |
| `source_ref.locator` | 1–200 |
| `source.title` | 1–300 |
| `source.author` | 1–200 |
| `source.publisher` | 0–200 (nullable) |
| `source.url` | 0–500 (nullable, bắt đầu bằng `https://`) |
| `source.note` | 0–1000 (nullable) |
| `character.name` | 1–100 |
| `character.title` | 1–150 |
| `character.lifespan` | 0–50 (nullable) |
| `character.bio` | 1–1200 |
| `character.alt_name` | 1–100 |
| `question.prompt` | 1–400 |
| `question.option` | 1–200 |
| `question.hint` | 1–600 |
| `question.explanation` | 1–600 |

### Số phần tử danh sách (min–max)

| Khóa | Giới hạn |
|---|---|
| `character.alt_names` | 0–10 |
| `location.dialogue` | 1–12 |
| `location.documents` | 1–2 |
| `document.source_refs` | 1–5 |
| `event.sources` | 0–10 (API admin; tệp `/data` dùng `minItems` = `FILE_EVENT_MIN_SOURCES` = 2) |
| `event.character_ids` | 0–10 |
| `location.unlock_requires` | 0–7 |
| `question.options.mcq` | 4–4 |
| `question.options.order` | 3–5 |

### Khoảng giá trị số (bao gồm hai đầu, min–max)

| Khóa | Giới hạn |
|---|---|
| `year` | -3000–2100 |
| `lon` | 102.0–117.5 |
| `lat` | 6.5–23.5 |
| `map_offset` | -60–60 |
| `difficulty` | 1–3 |
| `position` | 0–20 |
| `chapter.order` | 1–99 |

## Quy tắc kiểm tra

Thông báo luôn bắt đầu bằng mã quy tắc, ví dụ `E-REF: …`. Lỗi `E-*` làm `validate.py` thoát mã 1; cảnh báo `W-*` chỉ làm thoát mã 1 khi dùng `--strict` (vì vậy `--strict` thất bại khi còn sự kiện chưa kiểm chứng hoặc còn ảnh chưa rõ giấy phép). Nếu có bất kỳ lỗi tải tệp/schema nào, các quy tắc ngữ nghĩa bị bỏ qua.

| Mã | Nội dung |
|---|---|
| E-SCHEMA | Tệp không đọc được, JSON hỏng, thiếu tệp chương, hoặc vi phạm JSON Schema (thiếu khóa, sai kiểu, khóa thừa, vượt giới hạn) |
| E-MAP-FILE | Tệp bản đồ sai: `schema_version ≠ 1`, thiếu `projection` hoặc K ∉ {120, 160}, `mainland` < 60 đỉnh, không có đỉnh nào cách mỗi điểm mốc trong 0,15°, đảo thiếu `id/name/walkable/points`, thiếu Hoàng Sa/Trường Sa hoặc nhãn không đúng nguyên văn, thiếu nhãn "Biển Đông" |
| E-ID-UNIQUE | Trùng id nguồn, nhân vật, chương, địa điểm, sự kiện, câu hỏi, mảnh ghép; id mảnh ghép trùng id địa điểm |
| E-REF | Tham chiếu tới nguồn, nhân vật, địa điểm hoặc sự kiện không tồn tại (địa điểm/sự kiện phải cùng chương) |
| E-LIMITS | Độ dài chuỗi, số phần tử danh sách, `kind` nguồn, `url` không bắt đầu bằng `https://`, chuỗi bắt buộc bị `null`; `npc.appearance` không phải object, có khóa hoặc giá trị ngoài `limits.NPC_APPEARANCE` |
| E-RANGE | Số ngoài khoảng (`year`, `lon`, `lat`, `map_offset`, `difficulty`, `position`, `chapter.order`), sai kiểu số, `start_year > end_year`, `map_offset` không phải `[dx, dy]` |
| E-NFC | Chuỗi chưa chuẩn hóa NFC |
| E-SOURCES | Sự kiện có < 2 nguồn khác nhau không phải `web`; trích dẫn thiếu `locator`; `verified: true` mà `source_note` trống |
| E-CHRONO | `order` các chương không phải hoán vị 1..N; `start_year` giảm theo `order`; `sort_key // 100 ≠ year`; năm sự kiện ngoài `[start_year − 5, end_year + 5]` |
| E-COVERAGE | `revealed_by_location_id` không phải địa điểm của chương; địa điểm không hé lộ sự kiện nào |
| E-TIMELINE | < 5 sự kiện `in_timeline`, hoặc chúng có < 4 giá trị `sort_key` khác nhau |
| E-UNLOCK | Không có địa điểm nào mở sẵn (`unlock_requires` rỗng); `unlock_requires` tạo vòng lặp |
| E-COUNTS | Không đúng 3 chương (chỉ CLI/seed, không áp dụng khi admin sửa); 6–12 sự kiện, 5–7 địa điểm, ≥5 câu hỏi, ≥1 câu `order` mỗi chương; mỗi địa điểm đúng một mảnh ghép |
| E-QUESTION | `mcq` không đúng 4 phương án hoặc `answer` không phải chỉ số hợp lệ; `order` không có 3–5 phương án hoặc `answer` không phải hoán vị; phương án trùng nhau; `type` sai; địa điểm không có 1–2 câu hỏi |
| E-MAP | Bản đồ thiếu phép chiếu/đất liền hợp lệ; điểm `(lon, lat)` cách đất liền hoặc đảo đi được > 0,10°; vị trí nút sau `map_offset` cách đất > 40 px; hai nút cùng chương cách nhau < 56 px |
| W-UNVERIFIED | Sự kiện có `verified: false` (bình thường khi chưa đối chiếu bản in) |
| W-SOURCE-NOTE | `source_note` trống |
| W-UNLICENSED-IMAGE | Ảnh trong `images.json` chưa rõ giấy phép (xem mục Ảnh); `--strict` thất bại chừng nào còn ảnh loại này |

### Định dạng đường dẫn lỗi

- Lỗi JSON Schema: `<tệp>#<JSON pointer>`, ví dụ `chapters/ch1_bach_dang_938.json#/chapter/events/2/sources`; với import: `import#/…`.
- Quy tắc ngữ nghĩa dùng id, không dùng chỉ số: `chapters/<cid>/events/<eid>/sources`, `chapters/<cid>/locations/<lid>/map_offset`, `chapters/<cid>/questions/<qid>/options`, `sources/<sid>/url`, `characters/<id>/bio`.
- Riêng phần tử trong danh sách không có id dùng chỉ số: `…/dialogue/<i>/text`, `…/documents/<i>/body`, `…/options/<i>`; locator của trích dẫn: `…/sources/<source_id>/locator`, `…/documents/<i>/source_refs/<source_id>/locator`.
- Bản đồ: `map/schema_version`, `map/projection`, `map/mainland`, `map/anchors/<key>`, `map/islands/<id>`, `map/archipelagos/<id>`, `map/labels`.

## Tệp import (admin) [N6]

`POST /api/admin/import` (thêm `?dry_run=true` để chạy thử) nhận thân JSON ≤1 MB:

```json
{"schema_version": 1, "chapter": { "...": "một chapter đầy đủ" }, "sources": [], "characters": []}
```

Cả bốn khóa đều **bắt buộc**; `sources` và `characters` được phép là `[]`. Nguồn và nhân vật trong tệp được thêm hoặc cập nhật theo id, không bao giờ bị xóa. Các phần tử con của chương (địa điểm, sự kiện, câu hỏi) được thay bằng đúng tập trong tệp. Toàn bộ nội dung sau khi gộp phải qua validator (chế độ admin) thì mới được ghi. Lỗi cấu trúc trả 422 `validation_error` với `loc` dạng `import#/…`; lỗi ngữ nghĩa trả 422 `content_invalid` kèm danh sách issue.

## Ảnh (`images.json`)

Danh sách ảnh Wikimedia Commons (và, nếu có, ảnh chưa rõ giấy phép – xem imageUnclear) dùng trong game: chân dung nhân vật, ảnh tư liệu, ảnh thẻ sự kiện, ảnh nền địa điểm. Tệp ảnh nằm ở `game/assets/img/<file>`. Ảnh không phải khóa của nhân vật/sự kiện/địa điểm: mỗi ảnh tự liệt kê `subjects` mà nó minh họa, nên tệp chương, CSDL, bundle và `content_version` không đổi. Thiếu ảnh (hoặc thiếu cả tệp `images.json`) thì game vẽ hình minh họa như cũ.

Chỉ `data/validate.py` và `data/build_bundle.py` kiểm tra tệp này (không kiểm tra trong seed khi khởi động hay CRUD/import admin, vì ảnh là tài nguyên build của game, không vào CSDL). `build_bundle.py` sao chép nguyên byte sang `game/assets/data/images.json` để game đọc. `game/tools/fetch_images.py` tải, kiểm tra lại giấy phép trên API Commons và thu nhỏ ảnh; tác giả, giấy phép và các URL chỉ được điền bằng `--update-metadata`, không gõ tay.

### image

| Trường | Kiểu | Ràng buộc |
|---|---|---|
| `id` | id | duy nhất (E-ID-UNIQUE) |
| `file` | string | `^(portraits\|documents\|backgrounds)/[a-z0-9_]{3,64}\.(jpg\|png)$`, duy nhất; thư mục phải khớp vai trò (E-IMAGE-REF) |
| `commons_title` | string | `image.commons_title`, bắt đầu bằng `File:` |
| `commons_page_url` | string | `image.url`, bắt đầu bằng `https://commons.wikimedia.org/wiki/File:` |
| `original_url` | string | `image.url`, bắt đầu bằng `https://upload.wikimedia.org/` |
| `title` | string | `image.title`; chú thích tiếng Việt, chỉ nêu điều trang Commons ghi |
| `author` | string | `image.author`; "Unknown author" được ghi là "Không rõ tác giả" |
| `license` | enum | `Public domain`, `CC0`, `CC BY 2.0/2.5/3.0/4.0`, `CC BY-SA 2.0/2.5/3.0/4.0` (E-SCHEMA, E-IMAGE-LICENSE) |
| `license_url` | string \| null | `https://…`; bắt buộc và bắt đầu bằng `https://creativecommons.org/licenses/` với CC BY / CC BY-SA |
| `modifications` | string | `image.modifications`; ghi rõ cắt/thu nhỏ/định dạng |
| `crop` | null \| [x0, y0, x1, y1] | tỉ lệ 0..1 của ảnh gốc, cắt trước khi thu nhỏ |
| `subjects` | imageSubject[] | 1–6 phần tử |

### imageSubject

| Trường | Kiểu | Ràng buộc |
|---|---|---|
| `kind` | enum | `character` \| `location` \| `event`; id phải tồn tại (E-IMAGE-REF) |
| `id` | id | |
| `role` | enum | `character` → `portrait` (`portraits/`); `location` → `document` (`documents/`) hoặc `background` (`backgrounds/`); `event` → `thumbnail` (`documents/`) |
| `doc_index` | integer \| null | chỉ với `document`: chỉ số tư liệu của địa điểm, `< số tư liệu`; vai trò khác phải `null` |

### Giới hạn ảnh (`limits.IMAGE_*`)

| Khóa | Giới hạn |
|---|---|
| `image.title` | 1–200 |
| `image.author` | 1–300 |
| `image.modifications` | 1–400 |
| `image.commons_title` | 6–255 |
| `image.url` | 1–500 |
| `image.site_name` | 1–200 (chỉ ảnh chưa rõ giấy phép) |
| `image.note` | 1–200 (chỉ ảnh chưa rõ giấy phép) |
| Kích thước tối đa (px) | `portraits` 256×256, `documents` 640×640, `backgrounds` 1280×720 (kiểm bằng `fetch_images.py --check` và kiểm thử game) |
| Dung lượng mỗi tệp | `portraits` 40 000 B, `documents` 160 000 B, `backgrounds` 320 000 B (W-IMAGE-SIZE) |
| Tổng dung lượng | cảnh báo > 2 MB (W-IMAGE-BUDGET), lỗi > 3 MB (E-IMAGE-BUDGET) |
| Tổng ảnh chưa rõ giấy phép | lỗi > 1 MB (E-IMAGE-BUDGET, đường dẫn `images/unclear`; `limits.IMAGE_UNCLEAR_BUDGET_BYTES`) |

### Quy tắc ảnh

| Mã | Nội dung |
|---|---|
| E-SCHEMA | Vi phạm JSON Schema `imagesFile` (thiếu khóa, giấy phép ngoài danh sách, tên tệp sai mẫu, …) |
| E-ID-UNIQUE | Trùng `id` hoặc trùng `file` |
| E-IMAGE-LICENSE | Giấy phép không được chấp nhận; CC BY / CC BY-SA thiếu `license_url` Creative Commons |
| E-IMAGE-REF | Nhân vật/địa điểm/sự kiện không tồn tại; vai trò không hợp với `kind`; sai quy tắc `doc_index`; thư mục tệp không khớp vai trò |
| E-IMAGE-DUP | Cùng một `(kind, id, role, doc_index)` được hai ảnh nhận |
| E-LIMITS, E-NFC | Độ dài chuỗi theo `IMAGE_TEXT`; chuỗi chưa chuẩn hóa NFC |
| E-IMAGE-FILE | Không tìm thấy tệp trong `game/assets/img/` (chỉ khi thư mục này tồn tại) |
| E-IMAGE-BUDGET / W-IMAGE-BUDGET | Tổng dung lượng > 3 MB / > 2 MB |
| W-IMAGE-SIZE | Một tệp vượt dung lượng tối đa của thư mục |
| W-UNLICENSED-IMAGE | Ảnh chưa rõ giấy phép (`license: "unknown"`, xem mục imageUnclear); chỉ là cảnh báo, nhưng làm `validate.py --strict` thất bại chừng nào còn ảnh loại này |
| E-IMAGE-BUDGET (`images/unclear`) | Tổng dung lượng các ảnh chưa rõ giấy phép > 1 MB |

### imageUnclear (ảnh chưa rõ giấy phép)

Dạng thứ hai của một phần tử `images`, được chọn khi `license` là `"unknown"` (schema: `if license = "unknown" then imageUnclear else image`). Dùng cho chân dung lấy từ trang web (bảo tàng, đền thờ, cổng thông tin `.gov.vn`, báo chí) không ghi rõ giấy phép, chỉ cho mục đích học tập phi thương mại. Không dùng ảnh của hãng ảnh thương mại (Shutterstock, Getty, Alamy, …) hay ảnh có hình mờ; ảnh phải thể hiện đúng nhân vật, nếu không chắc thì bỏ qua. Mọi khóa đều bắt buộc, không có khóa thừa. `fetch_images.py` tải `original_url` (kèm `Referer: source_page_url`) rồi cắt/thu nhỏ như ảnh Commons; các bước kiểm tra Commons được bỏ qua.

| Trường | Kiểu | Ràng buộc |
|---|---|---|
| `id`, `file`, `crop`, `subjects` | | như `image` |
| `source_page_url` | string | `image.url`, bắt đầu bằng `https://`; trang hiển thị ảnh (bắt buộc) |
| `original_url` | string | `image.url`, bắt đầu bằng `https://`; URL tệp ảnh đã tải |
| `site_name` | string | `image.site_name`; tên trang/cơ quan, ví dụ "Báo Thanh Hóa" |
| `title` | string | `image.title`; ảnh thể hiện gì và ở đâu, theo đúng trang nguồn |
| `author` | string | `image.author`; người chụp/tác giả nếu trang có ghi, nếu không thì đúng "Không rõ". Không bịa tác giả hay giấy phép |
| `license` | const | `"unknown"` |
| `license_status` | const | `"unclear"` |
| `license_url` | null | luôn `null` |
| `note` | const | `"Chưa rõ giấy phép – sử dụng cho mục đích học tập phi thương mại"` (`limits.IMAGE_UNCLEAR_NOTE`) |
| `retrieved` | string | ngày tải, `YYYY-MM-DD` |
| `modifications` | string | `image.modifications` |

Gỡ toàn bộ ảnh chưa rõ giấy phép bằng một lệnh: `python game/tools/remove_unclear_images.py` (xóa tệp, xóa mục trong `images.json`, làm trống mục "Ảnh chưa rõ giấy phép" của `CREDITS.md` giữa hai dấu `<!-- unclear-images:start/end -->`, rồi chạy lại `build_bundle.py`; `--dry-run` chỉ liệt kê). Trang `/about` và phần giới thiệu trong game đọc từ manifest nên tự cập nhật. Muốn tạm ẩn mà không xóa (chỉ game desktop): đặt biến môi trường `BANDO_HIDE_UNCLEAR_IMAGES=1`; nhân vật đó quay về hình vẽ có chữ viết tắt như khi thiếu ảnh.

## Bản đồ (`map/vietnam_map.json`) [M2]

| Khóa | Nội dung |
|---|---|
| `schema_version` | `1` |
| `credit` | Dòng ghi công hiển thị trong game |
| `projection` | `{"K": 160, "lon0": 101.5, "lat0": 23.8}`; `x = (lon − lon0)·K`, `y = (lat0 − lat)·K`; K ∈ {120, 160}. Validator và game đều đọc giá trị này, không mã hóa cứng |
| `mainland` | Vòng điểm `[lon, lat]` (mở, không lặp điểm đầu), ≥60 đỉnh, đi qua 15 điểm mốc |
| `islands` | `[{id, name, walkable, points}]`; chỉ đảo `walkable: true` được tính là đất đi được |
| `archipelagos` | `hoang_sa`, `truong_sa`: `{id, label, label_lonlat, islands: [{name, lonlat, r_px}]}`; nhãn đúng nguyên văn "Quần đảo Hoàng Sa (Việt Nam)", "Quần đảo Trường Sa (Việt Nam)" |
| `labels` | `[{text, lonlat, size}]`, bắt buộc có "Biển Đông" |

Vị trí nút trên bản đồ = `project(lon, lat) + map_offset`; mọi phép vẽ, bán kính tương tác 56 px, điểm nhấp và bản đồ nhỏ đều dùng điểm này.
