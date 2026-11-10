# Bản đồ Sử Việt – Hành trình điều tra lịch sử

Trò chơi 2D góc nhìn từ trên xuống (top-down) về lịch sử Việt Nam: người chơi điều khiển nhân vật di chuyển trên bản đồ Việt Nam (có Hoàng Sa và Trường Sa), ghé các địa danh, đọc tư liệu, trả lời đúng tất cả câu hỏi để thu thập mảnh ghép và mở thẻ sự kiện, rồi sắp xếp các sự kiện thành dòng thời gian đúng.

![Bản đồ chương 1: nhân vật đứng ở Thành Đại La, các địa danh Cổ Loa, Bạch Đằng, Ái Châu còn khóa](docs/screenshots/world_map.jpg)

![Hội thoại ở Sông Bạch Đằng với Bác Thợ Rừng, bên phải là tranh chân dung Trần Hưng Đạo](docs/screenshots/quest_dialogue.jpg)

![Tư liệu "Trận Bạch Đằng năm 1288" kèm ảnh cọc nhọn Bạch Đằng và dòng ghi công tác giả, giấy phép](docs/screenshots/quest_document.jpg)

Ảnh chụp màn hình do nhóm tự kết xuất bằng `game/tools/make_screenshots.py`. Ảnh lịch sử trong game lấy từ Wikimedia Commons; ảnh lấy từ trang web chưa rõ giấy phép (nếu có) được ghi riêng ở mục "Ảnh chưa rõ giấy phép". Xem [CREDITS.md](CREDITS.md).

## Tính năng

- 3 chương: Ngô Quyền và trận Bạch Đằng 938; kháng chiến chống Nguyên – Mông lần 3 (1287–1288); khởi nghĩa Lam Sơn (1416–1428).
- Di chuyển bằng WASD/phím mũi tên hoặc nhấp/chạm để đi (tìm đường A*, không đi xuống biển); E/Enter/Space điều tra địa điểm; T mở dòng thời gian; Esc mở menu.
- Câu hỏi trắc nghiệm và sắp xếp thứ tự (mỗi câu 2 lần thử), gợi ý, chấm điểm (câu hỏi + dòng thời gian + tốc độ), sao. Đồng hồ tốc độ chạy khi đi trên bản đồ, trả lời câu hỏi và xếp dòng thời gian, không chạy khi đọc hội thoại, tư liệu, thẻ sự kiện. 3 sao khi điểm đạt 90% tổng điểm hoặc đạt tổng điểm trừ 200 (điểm tốc độ tối đa) trở lên: ch1/ch2 từ 900/1100, ch3 từ 1000/1200. Vì vậy trả lời đúng mọi câu ở lần đầu, không dùng gợi ý và xếp đúng dòng thời gian là đủ 3 sao mà không cần điểm tốc độ; chơi chưa hoàn hảo nhưng có thêm điểm tốc độ cũng đạt 3 sao nếu vượt ngưỡng.
- Luật "phải đủ chứng cứ": chỉ nhận mảnh ghép của một địa điểm khi trả lời đúng tất cả câu hỏi của địa điểm đó. Sai câu nào thì hiện màn hình "Chưa đủ chứng cứ" (câu sai và đáp án đúng), địa điểm vẫn mở và có dấu ! màu cam trên bản đồ và bản đồ nhỏ; chọn "Đọc lại tư liệu" để điều tra lại (đáp án được xáo lại vị trí). Điểm chỉ tính theo lần trả lời đầu tiên, nên làm lại không tăng điểm; thoát giữa chừng (Esc → "Thoát") hay đóng game sau khi đã trả lời cũng được tính là một lần điều tra chưa đủ chứng cứ.
- Màn hình "Cách chơi" hiện một lần khi vào bản đồ lần đầu; mở lại trong Cài đặt → Cách chơi.
- Chế độ "Ôn tập" (Leitner) cho các câu trả lời sai.
- Chơi bằng tài khoản (đồng bộ tiến độ lên máy chủ), chơi khách (lưu trong trình duyệt) hoặc ngoại tuyến (nội dung đóng gói sẵn); gộp tiến độ khách vào tài khoản.
- Trang web: đăng ký/đăng nhập, trang cá nhân, bảng xếp hạng, giới thiệu nguồn tham khảo.
- Quản trị: quản lý người dùng, CRUD sự kiện/câu hỏi, nhập chương bằng JSON (có chạy thử), thống kê analytics.

## Kiến trúc tóm tắt

- `backend/`: FastAPI + SQLAlchemy (SQLite khi phát triển, PostgreSQL khi triển khai), trang Jinja2 + JS thuần, phục vụ luôn bản build web của game tại `/play/app/` (nhúng vào `/play` bằng iframe cùng origin).
- `game/`: pygame-ce, biên dịch sang WebAssembly bằng pygbag; chạy được cả trên desktop. Game gọi API qua cầu nối JS `window.BandoBridge`.
- `data/`: nội dung JSON + bộ kiểm tra dùng chung với máy chủ.

Chi tiết: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), lược đồ dữ liệu: [docs/DATA_SCHEMA.md](docs/DATA_SCHEMA.md), ghi công: [CREDITS.md](CREDITS.md).

## Chạy cục bộ

Yêu cầu: Python **3.12** (không dùng 3.13/3.14: pygbag 0.9.3 và các bản ghim chỉ được kiểm tra với 3.12). Chạy mọi lệnh từ thư mục gốc dự án. Không cài `black` vào môi trường ảo này (pygbag sẽ tự định dạng lại mã nguồn; `build_web.py` sẽ từ chối build).

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements-dev.txt -r game\requirements.txt
python data\validate.py                      # kiểm tra dữ liệu (cảnh báo W-UNVERIFIED là bình thường)
python game\build_web.py                     # build bản web -> game\build\web
python -m uvicorn app.main:app --app-dir backend --reload --no-proxy-headers   # http://127.0.0.1:8000 (/play, /admin)
python game\main.py                          # game desktop (khách / ngoại tuyến)
python -m pytest backend\tests -q            # kiểm thử backend
python -m pytest game\tests -q               # kiểm thử game
```

Linux/macOS (bash):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt -r game/requirements.txt
python data/validate.py
python game/build_web.py
python -m uvicorn app.main:app --app-dir backend --reload --no-proxy-headers
python game/main.py
python -m pytest backend/tests -q
python -m pytest game/tests -q
```

Lưu ý:

- Hai bộ kiểm thử phải chạy **riêng** (mỗi bộ có `pytest.ini` riêng); không gộp thành một lệnh `pytest backend/tests game/tests`.
- Chạy kiểm thử trong một cửa sổ terminal sạch: các biến môi trường như `RATE_LIMIT_ENABLED` hay `GAME_BUILD_DIR` còn sót lại sẽ làm một số kiểm thử backend thất bại.
- Không có `.env` thì máy chủ vẫn chạy: dùng SQLite `backend/bando.db`, tự nạp 3 chương, tự sinh khóa phát triển vào `backend/.dev_secret_key`. Mẫu cấu hình: `.env.example`.
- Khi chưa build bản web, `/play` hiển thị hướng dẫn chạy `python game/build_web.py`.
- Game desktop: `$env:BANDO_OFFLINE = "1"` (bash: `BANDO_OFFLINE=1`) để ép chế độ ngoại tuyến. Bản lưu desktop nằm ở `~/.bando_vn`.
- Sau khi sửa dữ liệu: `python data\build_bundle.py` (cập nhật `game/assets/data/*`); sau khi sửa `limits.py`: `python data\build_schema.py`.
- Ảnh (tùy chọn, cần mạng và Pillow): danh sách ảnh Wikimedia Commons ở `data/images.json`, tệp ảnh ở `game/assets/img/`.

```powershell
python -m pip install -r game\tools\requirements-tools.txt   # Pillow, chỉ cho công cụ
python game\tools\fetch_images.py              # kiểm tra lại giấy phép trên Commons, tải và thu nhỏ ảnh
python game\tools\fetch_images.py --check      # (ngoại tuyến) tệp, kích thước, tổng dung lượng ≤ 3 MB
python game\tools\fetch_images.py --coverage   # (ngoại tuyến) nhân vật/tư liệu/địa điểm chưa có ảnh
python game\tools\fetch_images.py --page-images URL   # liệt kê ảnh của một trang web (src, alt, chú thích)
python game\tools\fetch_images.py --download URL --out .agents\x.jpg --referer TRANG   # tải ảnh gốc để xem trước
python game\tools\remove_unclear_images.py --dry-run  # liệt kê ảnh chưa rõ giấy phép; bỏ --dry-run để gỡ hết
python game\tools\make_screenshots.py          # ảnh chụp màn hình README và ảnh chia sẻ og-image.jpg
python game\tools\sprite_screens.py            # ảnh kiểm tra nhân vật bản đồ -> .agents\tasks\sprites-screens
```

### Các trang

`/` trang chủ · `/register`, `/login`, `/logout` · `/play` chơi game · `/dashboard` tiến độ cá nhân · `/leaderboard` bảng xếp hạng · `/about` giới thiệu và nguồn · `/admin`, `/admin/users`, `/admin/content` quản trị · `/api/health` kiểm tra tình trạng · `/docs` tài liệu API (OpenAPI).

## Tạo tài khoản quản trị

Cách 1 – qua biến môi trường (`.env` hoặc dashboard Render): đặt `ADMIN_EMAIL` và `ADMIN_PASSWORD` (tùy chọn `ADMIN_USERNAME`, `ADMIN_DISPLAY_NAME`). Khi khởi động, nếu chưa có người dùng với email đó, máy chủ tạo tài khoản vai trò `admin`. Nếu dùng nguyên mật khẩu mẫu của `.env.example`, log sẽ có WARNING.

Cách 2 – dòng lệnh (chạy trong `backend/`, mật khẩu nhập ẩn):

```powershell
cd backend
python -m app.cli create-admin --email admin@example.com --username admin --display-name "Quản trị viên"
python -m app.cli set-password --login admin        # đổi mật khẩu, đăng xuất mọi phiên cũ
python -m app.cli reseed-content                    # nạp lại nội dung từ /data, giữ tiến độ người chơi
python -m app.cli content-stats                     # đếm sự kiện/nguồn/nhân vật/mốc thời gian mỗi chương, liệt kê sự kiện thiếu nguồn (không đụng CSDL)
```

Quản trị viên nên dùng một tài khoản người chơi riêng để chơi game (xem "Giới hạn đã biết").

## Triển khai lên Render + Neon/Supabase

Tệp `Dockerfile` (multi-stage: kiểm tra dữ liệu và build bản web, rồi tạo image chạy với người dùng không phải root, 1 worker) và `render.yaml` (Render Blueprint) đã có sẵn.

1. Đẩy mã nguồn lên GitHub.
2. Tạo cơ sở dữ liệu PostgreSQL miễn phí trên Neon (hoặc Supabase) và sao chép chuỗi kết nối (dạng `postgresql://…?sslmode=require`; tiền tố `postgres://` cũng được, máy chủ tự chuẩn hóa).
3. Trên Render chọn "New → Blueprint", chọn kho mã; Render đọc `render.yaml`.
4. Điền `DATABASE_URL`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`. `SECRET_KEY` được Render tự sinh (đủ ≥32 ký tự), `APP_ENV=production`, `TRUSTED_PROXY_HOPS=1`.
5. Deploy, mở `https://<tên>.onrender.com/api/health`, rồi `/play`, rồi đăng nhập admin tại `/login`.
6. Gói free ngủ khi không dùng: lần mở đầu có thể mất khoảng 50 giây. Nếu không đặt `DATABASE_URL`, container dùng SQLite trong `/app/var`, **bị mất dữ liệu sau mỗi lần deploy/khởi động lại** (log có WARNING) – không dùng cấu hình này cho bản nộp chấm điểm.

Kiểm tra IP thật (`TRUSTED_PROXY_HOPS`), làm một lần sau deploy đầu tiên: đặt `LOG_LEVEL=DEBUG`, gọi `/api/health` từ điện thoại (4G) và từ laptop, xem log Render: giá trị `client_ip` phải trùng IP công cộng của từng thiết bị. Nếu sai (ví dụ có thêm CDN phía trước) thì chỉnh `TRUSTED_PROXY_HOPS` (2 khi có CDN), rồi trả `LOG_LEVEL` về `INFO`.

Cập nhật nội dung `/data` lên bản đã triển khai (Render free không có shell): đặt `SEED_ON_STARTUP=upsert` và deploy lại. Nội dung được cập nhật theo id, tiến độ người chơi được giữ; sửa đổi trong admin trên các id có trong `/data` sẽ bị ghi đè.

Docker cục bộ (nếu có Docker):

```bash
docker build -t bando .
docker run -p 8000:8000 -e SECRET_KEY=<chuỗi ngẫu nhiên ≥32 ký tự> bando
```

Chưa kiểm chứng trên máy phát triển: máy không cài Docker nên `docker build`/`docker run` và việc deploy Render chưa được chạy thử. Đã mô phỏng thay thế: build bản web bằng `game/build_web.py`, rồi chạy uvicorn với `APP_ENV=production`, `SECRET_KEY` 48 ký tự và SQLite tạm; `/api/health`, `/play`, HSTS và `Cache-Control` đều đúng; thiếu `SECRET_KEY` thì máy chủ từ chối khởi động (mã thoát khác 0).

## Soạn và kiểm chứng dữ liệu

Hướng dẫn đầy đủ: [data/README.md](data/README.md) và [docs/DATA_SCHEMA.md](docs/DATA_SCHEMA.md).

- Mỗi sự kiện trích ≥2 nguồn khác nhau không thuộc loại `web`; `locator` chỉ ghi đến cấp quyển/phần, không bịa số trang.
- Mọi sự kiện hiện để `verified: false`; `source_note` ghi các URL đã đối chiếu sơ bộ trên web. Chỉ đặt `verified: true` khi một thành viên đã mở bản in tại đúng vị trí trích dẫn, và ghi vào `source_note` ai kiểm, kiểm gì, khi nào.
- Trước khi nộp bản cuối, chạy `python data\validate.py --strict` (cảnh báo cũng tính là lỗi). Hiện lệnh này thất bại có chủ đích cho tới khi nhóm kiểm chứng xong bản in; lệnh cũng thất bại (W-UNLICENSED-IMAGE) chừng nào `data/images.json` còn ảnh chưa rõ giấy phép.
- Sau mỗi thay đổi dữ liệu: `python data\validate.py`, `python data\build_bundle.py`, rồi chạy lại kiểm thử backend (kiểm thử so khớp bundle API với bundle đóng gói).

## Dùng trong lớp học

Giới hạn tần suất mặc định tính theo IP: đăng nhập `RATE_LIMIT_LOGIN_IP=10/60` (10 lần/60 giây), đăng ký `RATE_LIMIT_REGISTER=30/3600`, analytics `RATE_LIMIT_ANALYTICS=120/60`; đăng nhập sai theo tài khoản `RATE_LIMIT_LOGIN_ACCOUNT=5/900`. Cả lớp dùng chung một IP công cộng (NAT) sẽ nhanh chạm giới hạn, khi đó nên tăng, ví dụ:

```text
RATE_LIMIT_LOGIN_IP=100/60
RATE_LIMIT_REGISTER=200/3600
```

Đặt trong `.env` hoặc dashboard Render rồi khởi động lại. Giới hạn theo tài khoản nên giữ nguyên. Quá giới hạn thì API trả 429 kèm `Retry-After`.

## Kiểm thử

Tự động: `python -m pytest backend\tests -q` và `python -m pytest game\tests -q` (chạy riêng). Kiểm thử backend bao gồm xác thực, CSRF, phân quyền, giới hạn tần suất, gộp tiến độ, bảng xếp hạng, admin, import và nội dung; kiểm thử game bao gồm điểm số, dòng thời gian, Leitner, bản đồ/tìm đường, lưu và đồng bộ, và một lượt chơi chương 1 có kịch bản. Nếu đặt `TEST_DATABASE_URL` (PostgreSQL), kiểm thử backend chạy trên CSDL đó.

### Danh sách kiểm thử thủ công

Các mục sau chưa được tự động hóa và chưa được kiểm chứng trên máy phát triển; cần người kiểm tra:

- [ ] Chrome và Firefox: mở `/play`, thanh "Đang tải trò chơi…" hiển thị trong lúc tải WASM.
- [ ] Nhấp "Nhấn vào màn hình để bắt đầu" (UME) thì game chạy; âm thanh phát sau cú nhấp đó.
- [ ] Bàn phím hoạt động trong iframe sau khi nhấp vào game; nút "Toàn màn hình".
- [ ] Android Chrome: chạm để đi, kéo thả thẻ dòng thời gian, nút "Điều tra".
- [ ] AC 15 – game không có API: dừng uvicorn (cùng cổng 8000), rồi chạy máy chủ thử của pygbag. Game phải vào chế độ "Ngoại tuyến" trong ≤10 giây sau khi tải WASM, chơi được và lưu được sau khi tải lại trang:

  ```powershell
  $env:PYTHONUTF8 = "1"
  python -m pygbag --no_opt --template game/web/bando.tmpl --icon game/web/favicon.png game
  ```

  Mở `http://localhost:8000`, Ctrl+C để dừng. Game desktop: `$env:BANDO_OFFLINE = "1"; python game\main.py`.
- [ ] AC 26 – ngoại tuyến sau khi đăng xuất (cùng origin):
  1. Chạy máy chủ bình thường tại `http://127.0.0.1:8000`. Đăng nhập bằng tài khoản U, chơi, rồi đăng xuất bằng nút trên header trang web.
  2. Trong DevTools bật chặn yêu cầu `*/api/*` (Chrome: Network → Request blocking). Tải lại `/play`. Game hiển thị "Ngoại tuyến".
  3. Chơi một địa điểm. DevTools → Application → Local Storage: `bando:save:v1:guest` thay đổi, `bando:save:v1:u<U>` không đổi.
  4. Tắt chặn, đăng nhập lại bằng U, kiểm tra tiến độ trên máy chủ của U (`/dashboard`) không đổi.
- [ ] Chơi ngoại tuyến khi đang đăng nhập, rồi tải lại khi có mạng: tiến độ được đồng bộ.
- [ ] Chơi khách có tiến độ, rồi đăng nhập: game hỏi "Phát hiện tiến độ chơi khách trên trình duyệt này. Gộp vào tài khoản?"; Gộp và Bỏ qua đều đúng.
- [ ] Các trang `/admin`, `/admin/users`, `/admin/content` thao tác được chỉ bằng bàn phím (Tab, Enter, phím mũi tên ở các tab).

## Giới hạn đã biết

- Bản web cần CDN `pygame-web.github.io/cdn/0.9.3` để tải runtime Python/WASM; CDN không truy cập được thì game web không chạy (game desktop vẫn chạy).
- Mã từ CDN chạy trên cùng origin với API: nếu CDN bị xâm nhập thì tương đương lỗ XSS cùng origin. Quản trị viên nên dùng một tài khoản người chơi riêng để chơi game.
- Bộ giới hạn tần suất nằm trong bộ nhớ một tiến trình: chỉ đúng với 1 worker, 1 instance.
- Điểm số tính ở phía client. Máy chủ chỉ nhận điểm của chương đã hoàn thành (đủ địa điểm và đã nộp dòng thời gian), giới hạn phần câu hỏi bằng điểm tính lại từ `answers` và phần dòng thời gian bằng điểm tính lại từ `timeline_order`, kẹp phần tốc độ trong 0–200. Server không chấm lại câu trả lời: `answers`, `timeline_order` và danh sách địa điểm vẫn do client khai, và mọi mã câu hỏi, khóa sắp xếp đều có trong gói nội dung công khai. Server chỉ kiểm tra điểm khai có khớp với câu trả lời, thứ tự dòng thời gian và trạng thái hoàn thành hay không, nên một yêu cầu dựng tay đầy đủ (mọi câu đúng ở lần đầu, dòng thời gian đúng) vẫn có thể đạt điểm tối đa và 3 sao.
- Sửa nội dung trong admin: người lưu sau ghi đè người lưu trước.
- Người dùng đóng trình duyệt khi vẫn đăng nhập: người khác chơi ngoại tuyến trên cùng trình duyệt sẽ ghi vào bản lưu của tài khoản đó cho tới khi phiên hết hạn.
- Trên Render free, thiếu `DATABASE_URL` thì SQLite trong container bị mất khi deploy lại.
- `docker build` và deploy Render chưa được chạy thử trên máy phát triển (không có Docker); Firefox và Android chưa kiểm thử.
- Nội dung lịch sử mới đối chiếu sơ bộ qua web, chưa đối chiếu bản in (`verified: false`).
- Chân dung lấy từ trang web chưa rõ giấy phép (nếu có) chỉ dùng cho mục đích học tập phi thương mại, ghi nguồn ở CREDITS.md (mục "Ảnh chưa rõ giấy phép"), trang /about và phần Giới thiệu trong game; `validate.py --strict` báo W-UNLICENSED-IMAGE cho chúng. Gỡ hết bằng `python game\tools\remove_unclear_images.py`; tạm ẩn trên game desktop bằng `BANDO_HIDE_UNCLEAR_IMAGES=1`. Hiện chưa có ảnh nào loại này: chưa tìm được ảnh thể hiện đúng nhân vật cho các nhân vật còn thiếu chân dung.

## Phân công nhóm

| Thành viên | MSSV | Vai trò |
|---|---|---|
| Phạm Xuân Lộc | 2431540010 | Nhóm trưởng – Task 1: ý tưởng, kịch bản, kiến trúc công nghệ |
| Phan Gia Bảo | 2431540023 | Task 2: thiết kế dữ liệu lịch sử có nguồn |
| Phạm Nguyên Y | 2431540057 | Task 3: bản đồ tương tác, di chuyển giữa các địa điểm |
| Nguyễn Hoài Lâm | 2431540189 | Task 4: quest, mảnh ghép, câu hỏi, dòng thời gian |
| Nguyễn Phan Hoàng Phú | 2431540015 | Task 5: điểm kiến thức, ôn tập, triển khai web |
