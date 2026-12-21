import argparse

import requests

if __package__:
    from .api_auth import api_auth_headers
else:
    from api_auth import api_auth_headers


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Tra cứu truy vấn trong semantic cache qua API hệ thống."
    )
    parser.add_argument(
        "--n-results",
        type=int,
        default=5,
        help="Số ứng viên cache tối đa (mặc định 5).",
    )
    parser.add_argument("--model", help="Embedding model (mặc định theo API).")
    parser.add_argument(
        "--api-url",
        default="http://127.0.0.1:8000",
        help="URL gốc của API (mặc định http://127.0.0.1:8000).",
    )
    args = parser.parse_args()
    if args.n_results < 1:
        parser.error("--n-results phải lớn hơn 0.")

    endpoint = f"{args.api_url.rstrip('/')}/query-cache"
    headers = api_auth_headers()
    print(f"API: {endpoint}")
    print("Nhập một truy vấn mỗi lượt. Để trống để thoát.")
    while True:
        try:
            query = input("\nTruy vấn: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not query:
            return 0

        payload = {"query": query, "n_results": args.n_results}
        if args.model is not None:
            payload["model"] = args.model

        try:
            response = requests.post(endpoint, json=payload, headers=headers, timeout=(10, 300))
            response.raise_for_status()
            body = response.json()
        except (requests.RequestException, ValueError) as exc:
            print(f"Lỗi tra cứu cache: {exc}")
            return 1

        if not isinstance(body, dict) or "match" not in body:
            print("API trả về dữ liệu tra cứu cache không hợp lệ.")
            return 1
        match = body["match"]
        if match is None:
            print("Không tìm thấy truy vấn còn hạn cho embedding model này.")
            continue

        for index, candidate in enumerate(match["candidates"], start=1):
            selected = " [ĐƯỢC CHỌN]" if candidate["selected"] else ""
            print(f"{index}. {candidate['query']}{selected}")
            print(
                f"   Cosine: {candidate['cosine_score']:.4f} | "
                f"Cross Encoder: {candidate['cross_encoder_score']:.4f}"
            )

        print(f"Điểm sau sigmoid của ứng viên tốt nhất: {match['relevance_score']:.4f}")


if __name__ == "__main__":
    raise SystemExit(main())
