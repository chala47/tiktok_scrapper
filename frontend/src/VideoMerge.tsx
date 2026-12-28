import { useState } from "react";
import type { FormEvent } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ?? "/api";

type MergeResult = {
  filename: string;
  download_url: string;
  video_count: number;
  width: number;
  height: number;
  fps: number;
  crossfade_duration: number;
  size_bytes: number;
};

function isMergeResult(value: unknown): value is MergeResult {
  if (typeof value !== "object" || value === null) return false;
  const result = value as Record<string, unknown>;
  return typeof result.filename === "string" &&
    typeof result.download_url === "string" &&
    result.download_url.startsWith("/videos/merged/") &&
    typeof result.video_count === "number" &&
    typeof result.width === "number" &&
    typeof result.height === "number" &&
    typeof result.fps === "number" &&
    typeof result.crossfade_duration === "number" &&
    typeof result.size_bytes === "number";
}

function errorMessage(payload: unknown, status: number): string {
  if (
    typeof payload === "object" &&
    payload !== null &&
    "error" in payload &&
    typeof payload.error === "string"
  ) {
    const detail = "errors" in payload ? `: ${JSON.stringify(payload.errors)}` : "";
    return `${payload.error}${detail}`;
  }
  return `Request failed (${status})`;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function VideoMerge() {
  const [user, setUser] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [maxVideos, setMaxVideos] = useState("5");
  const [width, setWidth] = useState("1080");
  const [height, setHeight] = useState("1920");
  const [fps, setFps] = useState("30");
  const [crossfade, setCrossfade] = useState("0.5");
  const [country, setCountry] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<MergeResult | null>(null);

  async function submitMerge(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cleanUser = user.trim().replace(/^@/, "");
    const numericWidth = Number(width);
    const numericHeight = Number(height);
    const numericFps = Number(fps);
    const numericCrossfade = Number(crossfade);

    if (startDate && endDate && endDate < startDate) {
      setError("The end date must be on or after the start date.");
      return;
    }
    if (numericWidth % 2 !== 0 || numericHeight % 2 !== 0) {
      setError("Width and height must be even numbers.");
      return;
    }
    if (numericCrossfade > 0 && numericCrossfade * numericFps < 1) {
      setError("Crossfade duration must be at least one output frame.");
      return;
    }

    setError(null);
    setResult(null);
    setLoading(true);
    try {
      const body: Record<string, string | number> = {
        user: cleanUser,
        start_date: startDate,
        max_videos: Number(maxVideos),
        width: numericWidth,
        height: numericHeight,
        fps: numericFps,
        crossfade_duration: numericCrossfade,
      };
      if (endDate) body.end_date = endDate;
      if (country.trim()) body.country = country.trim();

      const response = await fetch(`${API_BASE}/videos/merge-user`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const payload: unknown = await response.json().catch(() => null);
      if (!response.ok) throw new Error(errorMessage(payload, response.status));
      if (!isMergeResult(payload)) {
        throw new Error("The API returned an unexpected merge response.");
      }
      setResult(payload);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The video merge failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <section className="intro merge-intro">
        <p className="eyebrow">DOWNLOAD · COMPOSITE · EXPORT</p>
        <h1>Merge user videos</h1>
        <p className="intro-copy">
          Select a creator and date range to render their TikTok posts into one video.
          Clips use the configured background image and crossfade transition.
        </p>
      </section>

      <section className="search-panel merge-panel" aria-label="Video merge settings">
        <form onSubmit={submitMerge}>
          <div className="merge-form-grid">
            <label className="field merge-user-field">
              <span>TikTok username</span>
              <input
                type="text"
                value={user}
                onChange={(event) => setUser(event.target.value)}
                placeholder="@creator"
                autoComplete="off"
                required
              />
            </label>
            <label className="field">
              <span>Start date</span>
              <input
                type="date"
                value={startDate}
                onChange={(event) => setStartDate(event.target.value)}
                required
              />
            </label>
            <label className="field">
              <span>End date <span className="optional-label">OPTIONAL</span></span>
              <input type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} />
            </label>
            <label className="field">
              <span>Maximum videos</span>
              <input
                type="number"
                min="1"
                max="10"
                step="1"
                value={maxVideos}
                onChange={(event) => setMaxVideos(event.target.value)}
                required
              />
            </label>
            <label className="field">
              <span>Output width</span>
              <input
                type="number"
                min="2"
                max="3840"
                step="2"
                value={width}
                onChange={(event) => setWidth(event.target.value)}
                required
              />
            </label>
            <label className="field">
              <span>Output height</span>
              <input
                type="number"
                min="2"
                max="3840"
                step="2"
                value={height}
                onChange={(event) => setHeight(event.target.value)}
                required
              />
            </label>
            <label className="field">
              <span>Frame rate</span>
              <input
                type="number"
                min="1"
                max="60"
                step="1"
                value={fps}
                onChange={(event) => setFps(event.target.value)}
                required
              />
            </label>
            <label className="field">
              <span>Crossfade (seconds)</span>
              <input
                type="number"
                min="0"
                max="5"
                step="0.1"
                value={crossfade}
                onChange={(event) => setCrossfade(event.target.value)}
                required
              />
            </label>
            <label className="field">
              <span>Country code <span className="optional-label">OPTIONAL</span></span>
              <input
                type="text"
                maxLength={2}
                value={country}
                onChange={(event) => setCountry(event.target.value)}
                placeholder="US"
              />
            </label>
          </div>
          <div className="merge-submit-row">
            <button className="search-button" type="submit" disabled={loading}>
              {loading ? "Rendering video…" : "Create merged video"}
              {!loading && <span aria-hidden="true">→</span>}
            </button>
            {loading && (
              <p className="merge-progress" role="status">
                Fetching and rendering can take a few minutes. Detailed progress is shown in the API server logs.
              </p>
            )}
          </div>
          {error && <p className="error-message" role="alert">{error}</p>}
        </form>
      </section>

      {result && (
        <section className="merge-result" aria-live="polite">
          <div className="merge-result-copy">
            <p className="eyebrow">RENDER COMPLETE</p>
            <h2>{result.filename}</h2>
            <p>
              {result.video_count} {result.video_count === 1 ? "video" : "videos"} ·{" "}
              {result.width} × {result.height} · {result.fps} fps ·{" "}
              {result.crossfade_duration}s crossfade · {formatBytes(result.size_bytes)}
            </p>
          </div>
          <a className="download-button merge-download" href={`${API_BASE}${result.download_url}`}>
            Download merged MP4
          </a>
        </section>
      )}

      <footer>Rendered MP4 files are served by the same TikTok Scraper API.</footer>
    </>
  );
}
