# enterprise-chain-video

企業鏈鏈看的 IG 發文素材與自動發文排程（公開）。

- `ig/`：直式封面（1080×1920），IG 發文時由 API 從這裡抓。
- `queue/*.json`：要發的 Reels（文案、第一則留言、發文時間、狀態）。
- `videos/`：等著發的 Short，發完就自動刪除。
- `tools/ig_post.py`：GitHub Actions 每 15 分鐘執行一次，時間到就用 Instagram 官方 API 發文。
- `tools/ig_enqueue.py`：把一集的 Short 排進 queue。

這裡沒有任何密碼或 token，token 只存在 repo 的 Actions secrets（IG_ACCESS_TOKEN、IG_USER_ID）。
