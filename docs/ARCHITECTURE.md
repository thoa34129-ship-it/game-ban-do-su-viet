# Kiến trúc – Bản đồ Sử Việt

Tài liệu tóm tắt thiết kế đã triển khai.

## Tổng quan

Một ứng dụng FastAPI duy nhất trên một origin phục vụ:

1. API JSON dưới `/api`.
2. Các trang HTML Jinja2 (`/`, `/login`, `/register`, `/dashboard`, `/leaderboard`, `/about`, `/admin*`) kèm JS thuần trong `backend/static/js`.
3. Bản build web (pygbag/WASM) của game pygame-ce tại `/play/app/`, nhúng vào trang `/play` bằng `<iframe>` cùng origin.

Python trong trình duyệt không gọi HTTP trực tiếp. Cầu nối JS `window.BandoBridge` (nằm trong template `game/web/bando.tmpl`) thực hiện `fetch()` kèm cookie; Python gọi các hàm đồng bộ chỉ nhận/trả chuỗi ASCII ngắn và thăm dò (poll) kết quả mỗi khung hình. Trên desktop, cùng giao diện đó dùng `urllib.request` trong luồng nền. Nội dung soạn bằng JSON trong `/data`, được kiểm tra bằng bộ validator dùng chung, nạp vào DB khi khởi động và cũng được đóng gói sẵn vào game để chơi ngoại tuyến.

```mermaid
flowchart LR
  subgraph Browser
    P["/play wrapper (Jinja)"] --> IF["iframe /play/app/index.html<br/>pygbag runtime + game.apk"]
    IF -- "Python calls window.BandoBridge.*" --> BR["BandoBridge (JS, in template)"]
    BR -- "fetch same-origin<br/>cookies + X-CSRF-Token" --> API
    BR -- localStorage --> LS[("localStorage")]
    H["HTML pages: / /login /register /dashboard /leaderboard /admin*"] -- "fetch /api (static/js/api.js)" --> API
  end
  CDN["pygame-web.github.io/cdn/0.9.3<br/>(pythons.js, CPython WASM)"] -.-> IF
  subgraph Server["FastAPI (uvicorn) – one origin"]
    API["/api/* routers"] --> SVC[services] --> DB[("SQLite dev / PostgreSQL prod")]
    ST["/static, /play/app (StaticFiles)"]
    TPL["Jinja2 pages"]
  end
  DATA["/data/*.json + schema"] -- "seed on startup" --> DB
  DATA -- "build_bundle.py" --> GB["game/assets/data/content_bundle.json"]
```

Thành phần chính:

| Thư mục | Vai trò |
|---|---|
| `backend/app/content/` | `limits.py` (mọi giới hạn), `schema_gen.py`, `validation.py`, `bundle.py`, `stats.py` (báo cáo `content-stats`); chỉ dùng stdlib + jsonschema, được `data/*.py`, seed và admin dùng chung |
| `backend/app/` | `create_app()`, middleware ASGI thuần, `services/` (giữ bất biến), `routers/`, `security.py`, `seed.py`, `cli.py` |
| `game/logic/` | Logic thuần (điểm, dòng thời gian, Leitner, mở khóa, hình học, A*, gộp tiến độ), không import pygame (trừ `geo.build_land_mask`) |
| `game/core/`, `game/net/` | Lưu trữ, `SaveManager`, phiên chơi, analytics; `ApiClient` (cầu nối web / urllib desktop) |
| `game/scenes/`, `game/ui/`, `game/world/` | Các màn chơi, widget, bản đồ |

## Mô hình dữ liệu

```mermaid
erDiagram
  users ||--o{ progress : has
  users ||--o{ review_items : has
  users ||--o{ analytics_events : emits
  chapters ||--o{ locations : contains
  chapters ||--o{ events : contains
  chapters ||--o{ questions : contains
  chapters ||--o{ progress : "tracked in"
  locations ||--o{ events : "happened at (nullable)"
  locations ||--o{ questions : "asked at (nullable)"
  events ||--o{ event_sources : cites
  sources ||--o{ event_sources : "cited by"
  events ||--o{ event_characters : involves
  characters ||--o{ event_characters : "appears in"
  events ||--o{ questions : "about (nullable)"
  questions ||--o{ review_items : "queued in"
```

Ngoài sơ đồ còn có `location_reveals` (địa điểm hé lộ sự kiện) và `content_meta` (`schema_version`, `content_version`, `data_hash`, `seeded_at`). Khác thiết kế: `event_sources` và `event_characters` dùng khóa chính `(event_id, position)` để một nguồn có thể được trích hai lần mà không gây lỗi 500. Mọi cột thời gian dùng `UTCDateTime`; API trả về dạng `YYYY-MM-DDTHH:MM:SSZ`.

Khởi động (lifespan): `create_all` → nạp và kiểm tra bản đồ (lỗi → dừng) → seed theo `SEED_ON_STARTUP` (`never` | `if_empty` | `upsert`) → tạo admin từ `ADMIN_EMAIL`/`ADMIN_PASSWORD` nếu chưa có.

## Khởi động game

```mermaid
sequenceDiagram
  participant G as Game (Python/WASM)
  participant B as BandoBridge (JS)
  participant S as FastAPI
  participant L as localStorage
  G->>G: font, âm thanh, nội dung đóng gói, bản đồ
  G->>B: request("GET", "/api/auth/me") / request("GET", "/api/content/bundle")
  B->>S: fetch (credentials same-origin)
  S-->>B: 200 {user} / 200 bundle
  G->>B: poll(id) mỗi khung hình
  B-->>G: kết quả theo từng phần 32.768 ký tự
  alt me = 200 và user là object (Account)
    G->>L: last_owner = u<id>
    G->>G: tải save:v1:u<id>
    G->>S: 4b. PUT các chương dirty (record_to_in), rồi review nếu dirty
    G->>S: 4c. GET /api/progress
    S-->>G: tiến độ server
    G->>G: record = server (chương dirty: merge_chapter_local(server, record))
    G->>G: 4d. có tiến độ khách → hỏi "Gộp vào tài khoản?" → POST /api/progress/import-guest
  else me = 200 và user = null (Guest)
    G->>L: xóa last_owner, dùng save:v1:guest
  else mọi kết quả khác (Offline)
    G->>L: save:v1:<last_owner> nếu có, ngược lại save:v1:guest
  end
  G->>G: Menu với huy hiệu Trực tuyến / Khách / Ngoại tuyến
```

Quy tắc chọn chế độ là toàn phần: chỉ `200` có khóa `user` mới là Account/Guest; 404 HTML từ server thử của pygbag, lỗi mạng, timeout, JSON hỏng… đều là Offline. Nội dung API chỉ được dùng nếu qua `check_bundle`, ngược lại dùng bản đóng gói.

## Đăng nhập

```mermaid
sequenceDiagram
  participant U as Trình duyệt (auth.js)
  participant S as FastAPI
  U->>S: GET /login
  S-->>U: HTML + Set-Cookie bando_csrf (đọc được bằng JS)
  U->>S: POST /api/auth/login {login, password} + X-CSRF-Token = bando_csrf
  S->>S: CSRF khớp? giới hạn tần suất IP/tài khoản, argon2 verify
  S-->>U: 200 user + Set-Cookie bando_session=<JWT> (HttpOnly, SameSite=Lax, Secure ở prod) + bando_csrf mới
  U->>U: chuyển tới data-next (mặc định /play)
  Note over U,S: Mỗi yêu cầu sau: server nạp user theo sub, kiểm tra is_active và token_version, đọc role từ DB
```

Đăng xuất luôn đi qua `api.js::logout()`: xóa `bando:last_owner` trong localStorage, `POST /api/auth/logout`, rồi về `/`. Trong game, "Đăng xuất" điều hướng tới trang `/logout`.

## Đồng bộ tiến độ (H1)

Mỗi chương trong bản lưu cục bộ có hai phần: `record` (thành tích "đã từng đạt": điểm cao nhất, sao, hoàn thành, hợp các địa điểm) và `run` (lượt chơi hiện tại).

- Ở mọi chế độ (Account, Guest, Offline), tại mỗi điểm kích hoạt (hoàn thành địa điểm, nộp dòng thời gian, kết thúc ôn tập, về menu), `SaveManager` gộp `record = merge_chapter_local(record, payload_from_run(run))` rồi ghi bản lưu ngay. Vì vậy mở khóa chương, sao và thống kê luôn đúng cục bộ, kể cả khi đồng bộ thất bại.
- `record` là nguồn đồng bộ duy nhất: thân `PUT /api/progress/chapters/<id>` luôn là `record_to_in(record)` (cũng dùng cho `import-guest`).
- Mỗi thay đổi tăng `dirty_seq[c]`. Khi phản hồi 200 về: nếu `dirty_seq` không đổi thì `record = server` và xóa cờ dirty; nếu đã có thay đổi mới hơn thì gộp `merge_chapter_local(server, record_to_in(record))` và giữ dirty để gửi lại. Chỉ một yêu cầu đồng bộ chạy cùng lúc.
- 404 → bỏ cờ (chương đã bị xóa); 403 `csrf_failed` → gọi lại `/api/auth/me` để lấy cookie mới và thử lại một lần; 401 → giữ dirty, báo hết phiên; 422/4xx khác → bỏ cờ và báo "Không đồng bộ được chương X"; mạng/timeout/5xx → giữ dirty, hiện biểu tượng "Chưa đồng bộ".
- Ôn tập dùng `review_seq` theo cùng nguyên tắc.
- "Chơi lại chương" chỉ thay `run`; không bao giờ chạm vào `record`, `dirty_chapters`, `dirty_seq` hay `review`. Tiến độ của một lượt bị thay trước khi kịp đồng bộ vẫn được gửi lên vì nguồn đồng bộ là `record`.
- Luật "phải đủ chứng cứ": một địa điểm chỉ được hoàn thành (nhận mảnh ghép) khi mọi câu hỏi của nó kết thúc đúng (lần thử 1 hoặc 2). Nếu có câu sai, `SaveManager.attempt_location` tăng `run.location_attempts[loc]` (chỉ lưu cục bộ, không nằm trong thân đồng bộ; bản lưu cũ không có trường này vẫn nạp được) và lưu câu trả lời; đây cũng là một điểm kích hoạt (gộp, ghi, đồng bộ). Cả `attempt_location` lẫn `complete_location` chỉ giữ câu trả lời của lần làm ĐẦU TIÊN mỗi câu trong lượt, nên làm lại không tăng điểm. Câu trả lời của lần thất bại được đồng bộ qua `record.answers` (schema server không đổi); khi tạo lại `run` từ `record`, địa điểm chưa hoàn thành mà đã có câu trả lời được đánh dấu "chưa đủ chứng cứ". Câu sai ở lần thử đầu vào hàng ôn tập một lần cho mỗi lượt điều tra địa điểm.
- Rời địa điểm giữa chừng không xóa được lần trả lời đầu: sau mỗi lần thử (hoặc gợi ý) cảnh lưu cục bộ `run.pending_attempt` (không đồng bộ). Esc → "Thoát", hoặc đóng game rồi mở lại (`init_runs`), gọi `SaveManager.settle_attempt`: tính như một lần thất bại (giữ câu trả lời đầu, tăng `location_attempts`, dấu !, ghi ôn tập một lần); câu đang dở sau một lần sai hoặc đã dùng gợi ý được tính là sai. Nếu mọi câu đã đúng thì địa điểm được hoàn thành.
- Phía server, `services/progress.merge_chapter` là đơn điệu: hợp danh sách, OR `completed` (chỉ khi đủ mọi địa điểm và dòng thời gian), lấy max điểm/thời gian chơi. Một PUT không bao giờ làm giảm `best_score`, `stars`, `completed`, `completed_locations`, `fragments` hay `play_time_s`. Server và game chạy cùng bảng ca kiểm thử `game/tests/progress_cases.json`.

Đăng xuất qua header trang web xóa `last_owner`, nên một khách mở `/play` khi mất mạng sau đó sẽ ghi vào `save:v1:guest`, không ghi vào bản lưu của tài khoản cũ (AC 26; tự động hóa trong `game/tests/test_boot_mode.py::test_offline_after_logout_writes_guest`; cách kiểm tra thủ công xem README).

## Bảo mật

- Mật khẩu: argon2id. Phiên: cookie `bando_session` chứa JWT HS256, `HttpOnly; SameSite=Lax; Path=/`, thêm `Secure` khi `COOKIE_SECURE=true` (mặc định ở production). Thu hồi qua `token_version`.
- CSRF double-submit: mọi `POST/PUT/PATCH/DELETE` dưới `/api` (kể cả login/register) phải có `X-CSRF-Token` bằng cookie `bando_csrf`; cookie được xoay vòng khi đăng nhập, đăng ký, đăng xuất.
- Middleware ASGI thuần theo thứ tự RequestLog → SecurityHeaders → BodySizeLimit (64 KB, import 1 MB) → CSRF.
- Header: `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `X-Frame-Options: SAMEORIGIN`, và `Strict-Transport-Security: max-age=31536000` khi `APP_ENV=production`. CSP (`default-src 'self'; script-src 'self'; …; frame-ancestors 'self'`) chỉ gắn vào các trang render bằng Jinja2; template không có JS/CSS inline. `/play/app/*` không có CSP vì runtime pygbag cần CDN, `eval` và biên dịch WASM.
- Bộ nhớ đệm (M4): mọi phản hồi dưới `/play/app/` và `/static/` có `Cache-Control: no-cache` (không ghi đè header đã có), kèm ETag nên tải lại trả 304.
- IP client: uvicorn chạy `--no-proxy-headers`; `app/net.py::client_ip` lấy phần tử thứ `TRUSTED_PROXY_HOPS` tính từ bên phải của `X-Forwarded-For`, nên client không giả mạo được.
- Production thiếu `SECRET_KEY` hoặc ngắn hơn 32 ký tự: log CRITICAL và thoát mã 1 (AC 22).

## Giả định & rủi ro

- A2.8 [M5] – CDN pygbag (ghim bản 0.9.3) là mã được tin cậy chạy trên origin của chúng ta. CDN bị xâm nhập tương đương một lỗ XSS cùng origin. Chấp nhận cho đồ án môn học vì việc tự lưu bản sao CDN nằm ngoài phạm vi. Vì vậy quản trị viên nên dùng một tài khoản người chơi riêng để chơi game.
- Lý do dùng cookie httpOnly (diễn đạt lại): httpOnly ngăn script đọc và đánh cắp token phiên, nhưng không ngăn "cưỡi phiên" (session riding). Một script cùng origin (ví dụ mã CDN bị chèn độc) vẫn gửi được yêu cầu kèm cookie và đọc được `bando_csrf`, tức là hành động thay người dùng khi họ đang mở trang. httpOnly chỉ hạn chế việc mang phiên ra ngoài để dùng sau.
- Bộ giới hạn tần suất nằm trong bộ nhớ một tiến trình: chỉ đúng khi chạy 1 worker, 1 instance.
- Điểm số tính ở client. Server (`services/progress.merge_record`, cùng luật với `game/logic/progress_merge.py`) chỉ nhận `run` khi chương đã hoàn thành. Phần câu hỏi và dòng thời gian bị giới hạn bằng giá trị tính lại từ `answers`/`timeline_order` đã gộp (mỗi câu giữ câu trả lời nhiều điểm hơn, dòng thời gian giữ thứ tự nhiều điểm hơn). Phần tốc độ do client gửi (kẹp 0–200). Server không chấm lại câu trả lời: `answers` (`correct`/`attempts`/`hint_used`), `timeline_order` và `completed_locations` đều do client khai, và mọi mã địa điểm, mã câu hỏi, khóa sắp xếp đều có trong gói nội dung công khai. Vì vậy server chỉ bắt buộc `run` khớp với `answers`, `timeline_order` và trạng thái hoàn thành; một yêu cầu được dựng tay cho đủ địa điểm, mọi câu đúng ở lần đầu và dòng thời gian đúng thứ tự vẫn đạt điểm tối đa và 3 sao.
- Sửa nội dung trong admin: người ghi sau thắng (không có khóa lạc quan).
- Người dùng đóng trình duyệt khi vẫn đăng nhập: người khác chơi ngoại tuyến trên cùng trình duyệt sẽ ghi vào bản lưu của tài khoản đó cho tới khi phiên hết hạn (cùng mô hình tin cậy với một phiên còn mở).
- Nội dung lịch sử mới đối chiếu sơ bộ qua web; mọi sự kiện `verified: false` cho tới khi nhóm kiểm tra bản in.

## Kiểm chứng cầu nối JS

Spike §B19 5a (FEAT-004, `game/tools/bridge_spike/`) chạy tự động ở chế độ headless, game được phục vụ bởi uvicorn tại `/play/app/index.html`. Kết quả: ĐẠT, không cần phương án dự phòng.

| Mục | Kết quả |
|---|---|
| Trình duyệt | Chrome 154 (HeadlessChrome/154.0.0.0) và Edge 155 (HeadlessChrome/155.0.0.0) |
| Chế độ gọi | `BRIDGE_CALL_MODE = "direct"` (chế độ `eval` cũng đạt) |
| Phép chiếu | Giữ `K = 160` (bề mặt 2560×2768) |
| 1. Bundle qua API | Đạt: 70.022 ký tự, `content_version` tính lại trong trình duyệt khớp API, 3 chương, tên tiếng Việt nguyên vẹn |
| 2. Chuỗi lớn, phi ASCII | Đạt: JSON 494.037 ký tự (đã escape ASCII) chứa "Hoàng Sa", chia khối 32.768 ký tự qua `storageSet`, đọc lại giống hệt |
| 3. POST lớn | Đạt: 40 sự kiện analytics/1 yêu cầu (≈65 KB, dưới giới hạn 64 KB), 202 `accepted=40`, 0 sai lệch checksum trong SQLite |
| 4. Kiểu trả về | Đạt: cả `direct` và `window.eval` đều trả `str` Python |
| 5. Hiệu năng | Đạt: 300 lần blit khung nhìn trong 5,0 s = 60 fps |
| 6. Không cần COOP/COEP | Đạt: `crossOriginIsolated=false`, không có `SharedArrayBuffer`, vẫn khởi động |

Phát hiện khi chạy spike: pygbag 0.9.3 mở `main.py` bằng bảng mã hệ thống (cp1252 trên Windows) nên `build_web.py` chạy pygbag với `PYTHONUTF8=1`; pygbag đặt `sys.modules['js']`, nên module mạng nằm trong gói `net.js`; Edge headless với hồ sơ mới cần `--disable-extensions` và các cờ tắt điều tiết nền.

Chưa kiểm chứng: Firefox (máy không cài), thanh "Đang tải trò chơi…" khi tải WASM (cần người xem), cú nhấp UME thật (spike dùng `--ume_block 0`), âm thanh, cảm ứng Android. Các mục này nằm trong danh sách kiểm thử thủ công của README.
