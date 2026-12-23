import argparse
import csv
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


def is_valid_syntax(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def check_url(url: str, timeout: float = 6.0) -> dict:
    url = url.strip()
    if not url or url.startswith("#"):
        return {}

    if not is_valid_syntax(url):
        return {
            "url": url,
            "status": "invalid",
            "http_code": None,
            "final_url": None,
            "error": "Invalid URL syntax or scheme",
        }

    headers = {
        "User-Agent": "LinkHealthChecker/1.0 (+https://github.com/your-username/link-health-checker)"
    }
    request = Request(url, headers=headers, method="GET")

    try:
        with urlopen(request, timeout=timeout) as response:
            code = response.getcode()
            final_url = response.geturl()
            status = "ok" if 200 <= code < 400 else "broken"
            return {
                "url": url,
                "status": status,
                "http_code": code,
                "final_url": final_url,
                "error": None,
            }
    except HTTPError as exc:
        return {
            "url": url,
            "status": "broken",
            "http_code": exc.code,
            "final_url": exc.geturl(),
            "error": f"HTTP {exc.reason}",
        }
    except URLError as exc:
        return {
            "url": url,
            "status": "unreachable",
            "http_code": None,
            "final_url": None,
            "error": str(exc.reason),
        }
    except Exception as exc:
        return {
            "url": url,
            "status": "error",
            "http_code": None,
            "final_url": None,
            "error": str(exc),
        }


def load_urls(file_path: Path) -> list[str]:
    lines = file_path.read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def save_csv(results: list[dict], output_path: Path) -> None:
    fieldnames = ["url", "status", "http_code", "final_url", "error"]
    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)


def main() -> None:
    parser = argparse.ArgumentParser(description="Check URL syntax and HTTP reachability.")
    parser.add_argument("input_file", type=Path, help="Path to a text file containing one URL per line.")
    parser.add_argument("--workers", type=int, default=8, help="Number of concurrent threads (default: 8).")
    parser.add_argument("--timeout", type=float, default=6.0, help="Request timeout in seconds (default: 6.0).")
    parser.add_argument("--csv", type=Path, help="Optional path to export results as CSV.")
    parser.add_argument("--json", type=Path, help="Optional path to export results as JSON.")
    args = parser.parse_args()

    urls = load_urls(args.input_file)
    results: list[dict] = []

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(check_url, url, args.timeout): url for url in urls}
        for future in as_completed(futures):
            result = future.result()
            if result:
                results.append(result)

    results.sort(key=lambda item: item["url"])

    for item in results:
        print(f"[{item['status'].upper()}] {item['url']} -> {item['http_code'] or item['error']}")

    if args.csv:
        save_csv(results, args.csv)
    if args.json:
        args.json.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
