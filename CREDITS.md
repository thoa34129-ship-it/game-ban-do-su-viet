# Ghi công – Bản đồ Sử Việt

## Phông chữ

- **Be Vietnam Pro** (Regular, Bold) – Copyright 2021 The Be Vietnam Pro Project Authors (https://github.com/bettergui/BeVietnamPro). Giấy phép SIL Open Font License 1.1. Tệp: `game/assets/fonts/BeVietnamPro-Regular.ttf`, `BeVietnamPro-Bold.ttf`; giấy phép kèm theo: `game/assets/fonts/OFL.txt`. Tải từ kho `google/fonts`.

## Âm thanh

- **Interface Sounds 1.0** – Kenney (www.kenney.nl), giấy phép CC0 1.0 (public domain). Giấy phép kèm theo: `game/assets/sfx/LICENSE-CC0.txt`. Các tệp được đổi tên:

| Tệp trong game | Tệp gốc trong gói Kenney |
|---|---|
| `click.ogg` | `Audio/click_001.ogg` |
| `correct.ogg` | `Audio/confirmation_001.ogg` |
| `wrong.ogg` | `Audio/error_004.ogg` |
| `fragment.ogg` | `Audio/maximize_006.ogg` |
| `footstep.ogg` | `Audio/tick_002.ogg` |

## Phần mềm

- **pygame-ce** – GNU LGPL 2.1.
- **pygbag** (bản 0.9.3, runtime tải từ CDN `pygame-web.github.io/cdn/0.9.3`) – MIT. `game/web/bando.tmpl` là bản chỉnh sửa từ `default.tmpl` của pygbag 0.9.3 (bản gốc: `game/web/default.tmpl.orig`).
- **Pillow** (bản 11.3.0) – giấy phép MIT-CMU (HPND). Chỉ dùng trong công cụ `game/tools/fetch_images.py` và `game/tools/make_screenshots.py` (`game/tools/requirements-tools.txt`), không đóng gói vào game hay máy chủ.
- Phía máy chủ: FastAPI, Starlette, Uvicorn, SQLAlchemy, Pydantic, Jinja2, argon2-cffi, PyJWT, psycopg, jsonschema – theo giấy phép của từng dự án (MIT/BSD/Apache 2.0/LGPL).

## Bản đồ

- Đường viền đất liền và các đảo Phú Quốc, Côn Đảo, Cát Bà được đơn giản hóa từ **Natural Earth** 1:50m (public domain): lấy đa giác lớn nhất của Việt Nam, gắn 15 điểm mốc, rút gọn bằng Douglas–Peucker còn 150 đỉnh. Bạch Long Vĩ, Cái Bầu (Vân Đồn), các đảo của quần đảo Hoàng Sa và Trường Sa, các nhãn và nền các nước lân cận do nhóm phát triển vẽ tay theo tọa độ.
- Bản đồ minh họa, tỷ lệ gần đúng. Hoàng Sa và Trường Sa là lãnh thổ Việt Nam.

## Đồ họa

- Nhân vật người chơi, nút địa điểm, biểu tượng, bản đồ và giao diện trong game được vẽ bằng mã (`pygame.draw`) – sáng tác gốc của nhóm phát triển.
- Chân dung nhân vật lịch sử, ảnh tư liệu và ảnh nền trong cảnh điều tra lấy từ Wikimedia Commons, liệt kê đầy đủ ở mục "Ảnh (Wikimedia Commons)" bên dưới. Chân dung lấy từ trang web chưa rõ giấy phép (nếu có) được liệt kê riêng ở mục "Ảnh chưa rõ giấy phép".
- Logo `backend/static/img/logo.svg` và `game/web/favicon.png` (sinh bằng `game/tools/make_favicon.py`) – sáng tác gốc của nhóm phát triển.
- Ảnh chụp màn hình trong `docs/screenshots/` và ảnh chia sẻ `backend/static/img/og-image.jpg` là ảnh do nhóm phát triển tự kết xuất từ game (`game/tools/make_screenshots.py`), không phải tệp Commons.

## Ảnh (Wikimedia Commons)

Chỉ dùng tệp thuộc phạm vi công cộng (Public domain), CC0, CC BY hoặc CC BY-SA. Tác giả, giấy phép và liên kết lấy từ API Commons bằng `game/tools/fetch_images.py --update-metadata`; danh sách gốc (máy đọc được) là `data/images.json`. Ảnh đã được cắt, thu nhỏ và nén lại như ghi ở cột "Chỉnh sửa"; ảnh CC BY-SA sau khi chỉnh sửa vẫn giữ giấy phép CC BY-SA cùng phiên bản. Nhân vật, tư liệu hoặc địa điểm chưa có ảnh tự do phù hợp vẫn dùng hình vẽ minh họa.

| Tệp trong game | Tác phẩm | Tác giả | Giấy phép | Trang Commons | Chỉnh sửa |
|---|---|---|---|---|---|
| `game/assets/img/backgrounds/bach_dang_river.jpg` | Sông Bạch Đằng đoạn gần cửa sông, nhìn từ phà Đình Vũ | Viethavvh at vi.wikipedia | Public domain | [File:Cua song Bach Dang.JPG](https://commons.wikimedia.org/wiki/File:Cua_song_Bach_Dang.JPG) | Cắt tỉ lệ 16:9, thu nhỏ còn 1280×720 px, lưu JPEG (chất lượng 80); trong game được phủ lớp màu tối. |
| `game/assets/img/backgrounds/chi_lang_fields.jpg` | Đồng lúa nơi ải Chi Lăng xưa (Lạng Sơn), ảnh năm 2013 | Bùi Thụy Đào Nguyên | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0) | [File:Chi Lăng 2.jpg](https://commons.wikimedia.org/wiki/File:Chi_L%C4%83ng_2.jpg) | Cắt tỉ lệ 16:9, thu nhỏ còn 1280×720 px, lưu JPEG (chất lượng 80); trong game được phủ lớp màu tối. |
| `game/assets/img/documents/bai_coc_bach_dang.jpg` | Bãi cọc ngầm dựng lại trên sông Bạch Đằng, tái hiện trận địa cọc năm 938 | Goodmorninghpvn at Vietnamese Wikipedia | Public domain | [File:Bãi cọc cửa sông Bạch Đằng.jpg](https://commons.wikimedia.org/wiki/File:B%C3%A3i_c%E1%BB%8Dc_c%E1%BB%ADa_s%C3%B4ng_B%E1%BA%A1ch_%C4%90%E1%BA%B1ng.jpg) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/documents/bia_vinh_lang.jpg` | Bản sao bia Vĩnh Lăng (1433) ở Bảo tàng Lịch sử Quốc gia, Hà Nội | Gary Todd from Xinzheng, China | [CC0](https://creativecommons.org/publicdomain/zero/1.0/deed.en) | [File:Le Dynasty Stele, 1433, Copy (9738952790).jpg](https://commons.wikimedia.org/wiki/File:Le_Dynasty_Stele,_1433,_Copy_(9738952790).jpg) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/documents/binh_ngo_dai_cao.jpg` | Văn bản Bình Ngô đại cáo bằng chữ Hán | Nguyễn Trãi | Public domain | [File:Bình Ngô đại cáo 平吳大誥.png](https://commons.wikimedia.org/wiki/File:B%C3%ACnh_Ng%C3%B4_%C4%91%E1%BA%A1i_c%C3%A1o_%E5%B9%B3%E5%90%B3%E5%A4%A7%E8%AA%A5.png) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/documents/chi_lang_cai_kinh.jpg` | Dãy núi Cai Kinh và cánh đồng Chi Lăng (Lạng Sơn) | Viethavvh at vi.wikipedia | Public domain | [File:Quymon.JPG](https://commons.wikimedia.org/wiki/File:Quymon.JPG) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/documents/chi_lang_xuong_giang_map.jpg` | Lược đồ trận Chi Lăng – Xương Giang (1427) | Thanhliencusi | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | [File:Luoc do tran chi lang - xuong giang thang.jpg](https://commons.wikimedia.org/wiki/File:Luoc_do_tran_chi_lang_-_xuong_giang_thang.jpg) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/documents/co_loa_thanh.jpg` | Một đoạn tường thành Cổ Loa mùa lễ hội | Viethavvh at Vietnamese Wikipedia | Public domain | [File:Thanh co loa2.jpg](https://commons.wikimedia.org/wiki/File:Thanh_co_loa2.jpg) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/documents/coc_bach_dang_1288.jpg` | Cọc nhọn được cho là dùng trong trận Bạch Đằng năm 1288 (hiện vật trưng bày ở bảo tàng) | Bình Giang | Public domain | [File:Cọc nhọn Bạch Đằng 1288.JPG](https://commons.wikimedia.org/wiki/File:C%E1%BB%8Dc_nh%E1%BB%8Dn_B%E1%BA%A1ch_%C4%90%E1%BA%B1ng_1288.JPG) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/documents/dai_viet_su_ky_toan_thu.jpg` | Trang bìa Đại Việt sử ký toàn thư, bản in Nội các quan bản năm 1697 | The original uploader was Nguyễn Thanh Quang at Vietnamese Wikipedia. | Public domain | [File:DaiVietSuKyToanThu.png](https://commons.wikimedia.org/wiki/File:DaiVietSuKyToanThu.png) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/documents/den_kiep_bac_1904.jpg` | Đền Kiếp Bạc (Vạn Kiếp) năm 1904 | André Salles | Public domain | [File:Kiếp Bạc temple in 1904.jpg](https://commons.wikimedia.org/wiki/File:Ki%E1%BA%BFp_B%E1%BA%A1c_temple_in_1904.jpg) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/documents/khoi_nghia_lam_son_map.jpg` | Lược đồ khởi nghĩa Lam Sơn | Bienkhachthanhchu | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | [File:Khoi nghia lam son 500 01 (1) (Copy).jpg](https://commons.wikimedia.org/wiki/File:Khoi_nghia_lam_son_500_01_(1)_(Copy).jpg) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/documents/lang_ngo_quyen.jpg` | Lăng Ngô Quyền ở làng cổ Đường Lâm (Sơn Tây, Hà Nội), ảnh năm 2013 | Bùi Thụy Đào Nguyên | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0) | [File:Lăng Ngô Quyền.jpg](https://commons.wikimedia.org/wiki/File:L%C4%83ng_Ng%C3%B4_Quy%E1%BB%81n.jpg) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/documents/ngo_quyen_bach_dang_dong_ho.jpg` | Tranh khắc gỗ Đông Hồ: Ngô Quyền đại phá quân Nam Hán trên sông Bạch Đằng | Unknown artisan from the village of Dong Ho. | Public domain | [File:Ngô Quyền đại phá quân Nam Hán trên sông Bạch Đằng.jpg](https://commons.wikimedia.org/wiki/File:Ng%C3%B4_Quy%E1%BB%81n_%C4%91%E1%BA%A1i_ph%C3%A1_qu%C3%A2n_Nam_H%C3%A1n_tr%C3%AAn_s%C3%B4ng_B%E1%BA%A1ch_%C4%90%E1%BA%B1ng.jpg) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/documents/thang_long_1490.jpg` | Bản đồ kinh thành Thăng Long trong Hồng Đức bản đồ sách (1490) | Lê Thánh Tông (1442 - 1497) | Public domain | [File:Bản đồ kinh thành Thăng Long, theo Hồng Đức bản đồ sách 洪德版圖冊 (1490).jpg](https://commons.wikimedia.org/wiki/File:B%E1%BA%A3n_%C4%91%E1%BB%93_kinh_th%C3%A0nh_Th%C4%83ng_Long,_theo_H%E1%BB%93ng_%C4%90%E1%BB%A9c_b%E1%BA%A3n_%C4%91%E1%BB%93_s%C3%A1ch_%E6%B4%AA%E5%BE%B7%E7%89%88%E5%9C%96%E5%86%8A_(1490).jpg) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/documents/tot_dong_chuc_dong_map.jpg` | Lược đồ trận Tốt Động – Chúc Động (1426) | Thanhliencusi | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | [File:Trận Tốt Động Chúc Động 1426.jpg](https://commons.wikimedia.org/wiki/File:Tr%E1%BA%ADn_T%E1%BB%91t_%C4%90%E1%BB%99ng_Ch%C3%BAc_%C4%90%E1%BB%99ng_1426.jpg) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/documents/van_don_song_mang.jpg` | Sông Mang giữa đảo Cái Bàn và Vân Hải, nơi được cho là diễn ra trận Vân Đồn (ảnh năm 2010) | Phó Nháy | Public domain | [File:Battle of Vân Đồn.jpg](https://commons.wikimedia.org/wiki/File:Battle_of_V%C3%A2n_%C4%90%E1%BB%93n.jpg) | Thu nhỏ trong khung 560×420 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/portraits/le_loi.jpg` | Tượng đài Lê Lợi trước tòa nhà chính quyền tỉnh Thanh Hóa (ảnh năm 2006) | Nguyễn Thanh Quang | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | [File:Le Loi statue.JPG](https://commons.wikimedia.org/wiki/File:Le_Loi_statue.JPG) | Cắt khung chân dung tỉ lệ 4:5, thu nhỏ còn 192×240 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/portraits/ngo_quyen.jpg` | Tượng bán thân Ngô Quyền ở Bảo tàng Quân đội, Hà Nội (ảnh năm 2012) | Gary Todd from Xinzheng, China | [CC0](https://creativecommons.org/publicdomain/zero/1.0/deed.en) | [File:Ngo Quyen (897-944) Defeated Southern Han Invasion at Bach Dang River, 938, Led to Viet Independence (9732108093).jpg](https://commons.wikimedia.org/wiki/File:Ngo_Quyen_(897-944)_Defeated_Southern_Han_Invasion_at_Bach_Dang_River,_938,_Led_to_Viet_Independence_(9732108093).jpg) | Cắt khung chân dung tỉ lệ 4:5, thu nhỏ còn 192×240 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/portraits/nguyen_trai.jpg` | Chân dung Nguyễn Trãi, tranh lụa (Bảo tàng Lịch sử Quốc gia Việt Nam) | Không rõ tác giả | Public domain | [File:Nguyen Trai.jpg](https://commons.wikimedia.org/wiki/File:Nguyen_Trai.jpg) | Cắt khung chân dung tỉ lệ 4:5, thu nhỏ còn 192×240 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/portraits/thoat_hoan.jpg` | Phù điêu Thoát Hoan chui ống đồng ở Đền thờ Đức Thánh Trần, Quận 1, TP Hồ Chí Minh (ảnh năm 2021) | Phương Huy | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0) | [File:Đền thờ Đức Thánh Trần, Quận 1, tháng 12 năm 2021 (phù điêu Thoát Hoan chui ống đồng) (1).jpg](https://commons.wikimedia.org/wiki/File:%C4%90%E1%BB%81n_th%E1%BB%9D_%C4%90%E1%BB%A9c_Th%C3%A1nh_Tr%E1%BA%A7n,_Qu%E1%BA%ADn_1,_th%C3%A1ng_12_n%C4%83m_2021_(ph%C3%B9_%C4%91i%C3%AAu_Tho%C3%A1t_Hoan_chui_%E1%BB%91ng_%C4%91%E1%BB%93ng)_(1).jpg) | Cắt khung chân dung tỉ lệ 4:5, thu nhỏ còn 192×240 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/portraits/tran_hung_dao.jpg` | Tranh chân dung Trần Hưng Đạo (khuyết danh, đầu thế kỷ XX) | Không rõ tác giả | Public domain | [File:Painting of Trần Hưng Đạo (1228 - 1300), Nguyễn dynasty, Vietnam.jpg](https://commons.wikimedia.org/wiki/File:Painting_of_Tr%E1%BA%A7n_H%C6%B0ng_%C4%90%E1%BA%A1o_(1228_-_1300),_Nguy%E1%BB%85n_dynasty,_Vietnam.jpg) | Cắt khung chân dung tỉ lệ 4:5, thu nhỏ còn 192×240 px, lưu JPEG (chất lượng 80). |
| `game/assets/img/portraits/tran_nhan_tong.jpg` | Trần Nhân Tông, chi tiết tranh Trúc Lâm đại sĩ xuất sơn đồ (thế kỷ XIV) | Không rõ tác giả | Public domain | [File:Portrait of Emperor Trần Nhân Tông.png](https://commons.wikimedia.org/wiki/File:Portrait_of_Emperor_Tr%E1%BA%A7n_Nh%C3%A2n_T%C3%B4ng.png) | Cắt khung chân dung tỉ lệ 4:5, thu nhỏ còn 192×240 px, lưu JPEG (chất lượng 80). |

## Ảnh chưa rõ giấy phép

Mục này liệt kê các chân dung lấy từ trang web (bảo tàng, đền thờ, cổng thông tin, báo chí) mà giấy phép chưa rõ. Nhóm chỉ dùng chúng cho mục đích học tập phi thương mại, ghi rõ nguồn, và không dùng ảnh của các hãng ảnh thương mại hay ảnh có hình mờ. Tác giả hoặc chủ sở hữu ảnh có thể liên hệ nhóm phát triển để gỡ ảnh. Gỡ toàn bộ các ảnh này bằng một lệnh: `python game\tools\remove_unclear_images.py` (xem trước bằng `--dry-run`).

Khi có ảnh, bảng có các cột: Tệp trong game | Ảnh thể hiện | Nguồn (tên trang + liên kết) | Tác giả | Ngày lấy | Chỉnh sửa.

<!-- unclear-images:start -->
_Hiện không dùng ảnh chưa rõ giấy phép._
<!-- unclear-images:end -->

## Nội dung lịch sử

Tóm tắt, hội thoại và tư liệu trong game là lời diễn ý của nhóm phát triển dựa trên các nguồn liệt kê trong `data/sources.json` (Đại Việt sử ký toàn thư, Khâm định Việt sử thông giám cương mục, Việt sử lược, Lam Sơn thực lục, Bình Ngô đại cáo, Lịch sử Việt Nam – Viện Sử học, Đại cương lịch sử Việt Nam, SGK Lịch sử và Địa lí 6/7). Không chép nguyên văn bản dịch hiện đại.
