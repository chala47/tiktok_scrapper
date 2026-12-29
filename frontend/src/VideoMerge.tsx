import { useRef, useState } from "react";
import type { FormEvent } from "react";
import SavedFollowUpSelect from "./SavedFollowUpSelect";

const API_BASE = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ?? "/api";
const LOCAL_MERGE_BASE = import.meta.env.VITE_LOCAL_MERGE_BASE_URL?.replace(/\/$/, "") ?? "/local-merge";
const MAX_SELECTED_VIDEOS = 10;
const MAX_MONITOR_RUNS = 500;
const MAX_BACKGROUND_IMAGE_BYTES = 20 * 1024 * 1024;
const BACKGROUND_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];

type UserVideo = {
  id: string;
  type: string;
  description: string | null;
  created_at: string | null;
  cover: string | null;
  link: string | null;
  monitor_source?: string;
  monitor_saved_at?: string;
};

type VideoPage = {
  videos: UserVideo[];
  next_cursor: string | null;
  has_more: boolean;
};

type MonitorPick = {
  video_id: string;
  link: string | null;
  description: string | null;
  cover: string | null;
  creator: string | null;
  posted_at: string | null;
};

type MonitorRun = {
  started_at: string;
  entity_type: "hashtag" | "profile";
  target_kind: "single" | "category";
  target: string;
  videos: MonitorPick[];
};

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

function isOptionalString(value: unknown): value is string | null {
  return value === null || typeof value === "string";
}

function isUserVideo(value: unknown): value is UserVideo {
  if (typeof value !== "object" || value === null) return false;
  const video = value as Record<string, unknown>;
  return typeof video.id === "string" &&
    typeof video.type === "string" &&
    isOptionalString(video.description) &&
    isOptionalString(video.created_at) &&
    isOptionalString(video.cover) &&
    isOptionalString(video.link);
}

function isVideoPage(value: unknown): value is VideoPage {
  if (typeof value !== "object" || value === null) return false;
  const page = value as Record<string, unknown>;
  return Array.isArray(page.videos) &&
    page.videos.every(isUserVideo) &&
    (typeof page.next_cursor === "string" || page.next_cursor === null) &&
    typeof page.has_more === "boolean";
}

function isMonitorPick(value: unknown): value is MonitorPick {
  if (typeof value !== "object" || value === null) return false;
  const pick = value as Record<string, unknown>;
  return typeof pick.video_id === "string" &&
    /^\d{10,25}$/.test(pick.video_id) &&
    isOptionalString(pick.link) &&
    isOptionalString(pick.description) &&
    isOptionalString(pick.cover) &&
    isOptionalString(pick.creator) &&
    isOptionalString(pick.posted_at);
}

function isMonitorRun(value: unknown): value is MonitorRun {
  if (typeof value !== "object" || value === null) return false;
  const run = value as Record<string, unknown>;
  return typeof run.started_at === "string" &&
    (run.entity_type === "hashtag" || run.entity_type === "profile") &&
    (run.target_kind === "single" || run.target_kind === "category") &&
    typeof run.target === "string" &&
    Array.isArray(run.videos) &&
    run.videos.every(isMonitorPick);
}

function isMergeResult(value: unknown): value is MergeResult {
  if (typeof value !== "object" || value === null) return false;
  const result = value as Record<string, unknown>;
  return typeof result.filename === "string" &&
    typeof result.download_url === "string" &&
    result.download_url.startsWith("/download_tiktok_merged_video/") &&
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

function formatDate(value: string | null): string {
  if (!value) return "Date unavailable";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Date unavailable"
    : new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeZone: "UTC" }).format(date);
}

export default function VideoMerge() {
  const backgroundImageInput = useRef<HTMLInputElement>(null);
  const [source, setSource] = useState<"user" | "monitor">("user");
  const [user, setUser] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [videos, setVideos] = useState<UserVideo[]>([]);
  const [searched, setSearched] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [cursor, setCursor] = useState<string | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [width, setWidth] = useState("1080");
  const [height, setHeight] = useState("1920");
  const [fps, setFps] = useState("30");
  const [crossfade, setCrossfade] = useState("0.5");
  const [country, setCountry] = useState("");
  const [backgroundImage, setBackgroundImage] = useState<File | null>(null);
  const [loadingVideos, setLoadingVideos] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [merging, setMerging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<MergeResult | null>(null);

  function clearSearchResults() {
    setVideos([]);
    setSearched(false);
    setSelectedIds(new Set());
    setCursor(null);
    setHasMore(false);
    setResult(null);
    setError(null);
  }

  async function requestVideoPage(nextCursor: string | null, append: boolean) {
    const params = new URLSearchParams({
      user: user.trim().replace(/^@/, ""),
      sort: "latest",
    });
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    if (nextCursor) params.set("cursor", nextCursor);

    const response = await fetch(`${API_BASE}/users/videos?${params.toString()}`);
    const payload: unknown = await response.json().catch(() => null);
    if (!response.ok) throw new Error(errorMessage(payload, response.status));
    if (!isVideoPage(payload)) throw new Error("The API returned an unexpected video list.");

    setVideos((current) => append ? [...current, ...payload.videos] : payload.videos);
    setSearched(true);
    setCursor(payload.next_cursor);
    setHasMore(payload.has_more);
  }

  async function requestMonitorPicks() {
    const response = await fetch(`${API_BASE}/monitor/runs?limit=${MAX_MONITOR_RUNS}`);
    const payload: unknown = await response.json().catch(() => null);
    if (!response.ok) throw new Error(errorMessage(payload, response.status));
    if (!Array.isArray(payload) || !payload.every(isMonitorRun)) {
      throw new Error("The API returned an unexpected monitor-picks response.");
    }

    const seenIds = new Set<string>();
    const monitorVideos: UserVideo[] = [];
    for (const run of payload) {
      const monitorSource = run.entity_type === "hashtag"
        ? `#${run.target}`
        : run.target_kind === "category" ? `Profile category: ${run.target}` : `@${run.target}`;
      for (const pick of run.videos) {
        if (seenIds.has(pick.video_id)) continue;
        seenIds.add(pick.video_id);
        monitorVideos.push({
          id: pick.video_id,
          type: "video",
          description: pick.description,
          created_at: pick.posted_at,
          cover: pick.cover,
          link: pick.link,
          monitor_source: monitorSource,
          monitor_saved_at: run.started_at,
        });
      }
    }

    setVideos(monitorVideos);
    setSearched(true);
    setCursor(null);
    setHasMore(false);
  }

  async function searchVideos(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (source === "user" && !user.trim()) {
      setError("Enter a TikTok username.");
      return;
    }
    if (source === "user" && startDate && endDate && endDate < startDate) {
      setError("The end date must be on or after the start date.");
      return;
    }

    clearSearchResults();
    setLoadingVideos(true);
    try {
      if (source === "monitor") await requestMonitorPicks();
      else await requestVideoPage(null, false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load videos.");
    } finally {
      setLoadingVideos(false);
    }
  }

  async function loadMoreVideos() {
    if (!cursor || loadingMore) return;
    setLoadingMore(true);
    setError(null);
    try {
      await requestVideoPage(cursor, true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load more videos.");
    } finally {
      setLoadingMore(false);
    }
  }

  function toggleVideo(videoId: string) {
    if (!selectedIds.has(videoId) && selectedIds.size >= MAX_SELECTED_VIDEOS) {
      setError(`Select no more than ${MAX_SELECTED_VIDEOS} videos per merge.`);
      return;
    }
    setError(null);
    setSelectedIds((current) => {
      const updated = new Set(current);
      if (updated.has(videoId)) updated.delete(videoId);
      else updated.add(videoId);
      return updated;
    });
  }

  async function mergeSelectedVideos(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const videoIds = videos
      .filter((video) => selectedIds.has(video.id) && video.type === "video")
      .map((video) => video.id);
    if (!videoIds.length) {
      setError("Select at least one video post to merge.");
      return;
    }

    const numericWidth = Number(width);
    const numericHeight = Number(height);
    const numericFps = Number(fps);
    const numericCrossfade = Number(crossfade);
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
    setMerging(true);
    try {
      const body: Record<string, string | number | string[]> = {
        user: source === "monitor" ? "monitor-picks" : user.trim().replace(/^@/, ""),
        video_ids: videoIds,
        width: numericWidth,
        height: numericHeight,
        fps: numericFps,
        crossfade_duration: numericCrossfade,
      };
      if (source === "user" && startDate) body.start_date = startDate;
      if (source === "user" && endDate) body.end_date = endDate;
      if (country.trim()) body.country = country.trim();

      let requestInit: RequestInit;
      if (backgroundImage) {
        const formData = new FormData();
        formData.set("options", JSON.stringify(body));
        formData.set("background_image", backgroundImage);
        requestInit = { method: "POST", body: formData };
      } else {
        requestInit = {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        };
      }
      const response = await fetch(`${LOCAL_MERGE_BASE}/merge_tiktok_user_videos`, requestInit);
      const payload: unknown = await response.json().catch(() => null);
      if (!response.ok) throw new Error(errorMessage(payload, response.status));
      if (
        typeof payload !== "object" ||
        payload === null ||
        !("success" in payload) ||
        payload.success !== true ||
        !("output" in payload) ||
        !isMergeResult(payload.output)
      ) {
        if (typeof payload === "object" && payload !== null && "error" in payload &&
          typeof payload.error === "string") {
          throw new Error(payload.error);
        }
        throw new Error("The API returned an unexpected merge response.");
      }
      setResult(payload.output);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The video merge failed.");
    } finally {
      setMerging(false);
    }
  }

  const selectableVideos = videos.filter((video) => video.type === "video");

  return (
    <>
      <section className="intro merge-intro">
        <p className="eyebrow">LOCAL DOWNLOAD · LOCAL RENDER</p>
        <h1>Choose videos to merge</h1>
        <p className="intro-copy">
          Choose a creator’s posts or saved Monitor picks, select the clips you want, and render them on this PC.
          The deployed scraper handles TikTok access. A separate local Python worker downloads
          the selected clips and runs FFmpeg on this PC.
        </p>
      </section>

      <section className="search-panel merge-panel" aria-label="Find TikTok videos">
        <form onSubmit={searchVideos}>
          <div className="merge-source-row">
            <label className="field merge-source-field">
              <span>Video source</span>
              <select
                value={source}
                disabled={loadingVideos || merging}
                onChange={(event) => {
                  setSource(event.target.value === "monitor" ? "monitor" : "user");
                  clearSearchResults();
                }}
              >
                <option value="user">Creator’s posts</option>
                <option value="monitor">Saved monitor picks</option>
              </select>
            </label>
            <p className="merge-source-note">
              {source === "user"
                ? "Choose a saved profile or enter a username to fetch posts."
                : `Load unique saved videos from the latest ${MAX_MONITOR_RUNS} monitor runs.`}
            </p>
          </div>
          <div className="merge-search-grid">
            {source === "user" ? (
              <>
                <label className="field merge-user-field">
                  <span>TikTok username</span>
                  <div className="api-user-input">
                    <SavedFollowUpSelect
                      entityType="profile"
                      compact
                      onSelect={(target) => {
                        setUser(target);
                        clearSearchResults();
                      }}
                    />
                    <input
                      type="text"
                      value={user}
                      onChange={(event) => {
                        setUser(event.target.value);
                        clearSearchResults();
                      }}
                      placeholder="@creator"
                      autoComplete="off"
                      required
                    />
                  </div>
                </label>
                <label className="field">
                  <span>Posted from <span className="optional-label">OPTIONAL</span></span>
                  <input
                    type="date"
                    value={startDate}
                    onChange={(event) => {
                      setStartDate(event.target.value);
                      clearSearchResults();
                    }}
                  />
                </label>
                <label className="field">
                  <span>Posted to <span className="optional-label">OPTIONAL</span></span>
                  <input
                    type="date"
                    value={endDate}
                    onChange={(event) => {
                      setEndDate(event.target.value);
                      clearSearchResults();
                    }}
                  />
                </label>
              </>
            ) : (
              <p className="merge-source-note merge-monitor-note">
                These picks were saved by Monitor follow-ups. Duplicate video IDs across runs appear once.
              </p>
            )}
            <button className="search-button" type="submit" disabled={loadingVideos || merging}>
              {loadingVideos
                ? source === "monitor" ? "Loading saved picks…" : "Loading posts…"
                : source === "monitor" ? "Load monitor picks" : "Find videos"}
              {!loadingVideos && <span aria-hidden="true">→</span>}
            </button>
          </div>
        </form>
      </section>

      {(videos.length > 0 || loadingVideos || searched) && (
        <section className="merge-video-section" aria-live="polite">
          <div className="results-heading">
            <div>
              <p className="eyebrow">{source === "monitor" ? "MONITOR SAVED VIDEOS" : "USER POSTS"}</p>
              <h2>{source === "monitor"
                ? "Saved monitor picks"
                : user.trim().startsWith("@") ? user.trim() : `@${user.trim()}`}</h2>
            </div>
            <span className="result-count">
              {selectedIds.size} selected · {selectableVideos.length} videos loaded
            </span>
          </div>

          {videos.length > 0 ? (
            <div className="merge-video-grid">
              {videos.map((video) => {
                const isPhoto = video.type !== "video";
                return (
                  <article
                    className={`merge-video-card${selectedIds.has(video.id) ? " selected" : ""}${isPhoto ? " photo" : ""}`}
                    key={video.id}
                  >
                    <label className="merge-video-choice">
                      <input
                        type="checkbox"
                        checked={selectedIds.has(video.id)}
                        disabled={isPhoto || merging}
                        onChange={() => toggleVideo(video.id)}
                        aria-label={`Select video ${video.id}`}
                      />
                      {video.cover
                        ? <img src={video.cover} alt="" loading="lazy" />
                        : <span className="merge-video-placeholder" aria-hidden="true">▶</span>}
                      <span className="merge-video-meta">
                        <strong>{isPhoto ? "Photo post" : video.description || "TikTok video"}</strong>
                        <span>
                          {video.monitor_source
                            ? `${video.monitor_source} · saved ${formatDate(video.monitor_saved_at ?? null)}`
                            : formatDate(video.created_at)}
                        </span>
                        <code>ID {video.id}</code>
                      </span>
                    </label>
                    {video.link && (
                      <a href={video.link} target="_blank" rel="noreferrer">Open post ↗</a>
                    )}
                  </article>
                );
              })}
            </div>
          ) : (
            <div className="merge-empty-state">
              {loadingVideos
                ? source === "monitor" ? "Loading saved monitor picks…" : "Fetching posts from TikTok…"
                : source === "monitor" ? "No saved monitor videos were found." : "No posts matched this search."}
            </div>
          )}

          {hasMore && cursor && (
            <div className="load-more-row">
              <button
                className="load-more-button"
                type="button"
                onClick={() => void loadMoreVideos()}
                disabled={loadingMore || merging}
              >
                {loadingMore ? "Loading…" : "Load more posts"}
              </button>
            </div>
          )}
        </section>
      )}

      {videos.length > 0 && (
        <section className="search-panel merge-panel" aria-label="Local render settings">
          <div className="follow-up-panel-heading">
            <div>
              <p className="eyebrow">RENDER SETTINGS</p>
              <h2>{selectedIds.size} of {MAX_SELECTED_VIDEOS} clips selected</h2>
            </div>
          </div>
          <form onSubmit={mergeSelectedVideos}>
            <div className="merge-form-grid">
              <label className="field">
                <span>Output width</span>
                <input type="number" min="2" max="3840" step="2" value={width} onChange={(event) => setWidth(event.target.value)} required />
              </label>
              <label className="field">
                <span>Output height</span>
                <input type="number" min="2" max="3840" step="2" value={height} onChange={(event) => setHeight(event.target.value)} required />
              </label>
              <label className="field">
                <span>Frame rate</span>
                <input type="number" min="1" max="60" step="1" value={fps} onChange={(event) => setFps(event.target.value)} required />
              </label>
              <label className="field">
                <span>Crossfade (seconds)</span>
                <input type="number" min="0" max="5" step="0.1" value={crossfade} onChange={(event) => setCrossfade(event.target.value)} required />
              </label>
              <label className="field">
                <span>Country code <span className="optional-label">OPTIONAL</span></span>
                <input type="text" maxLength={2} value={country} onChange={(event) => setCountry(event.target.value)} placeholder="US" />
              </label>
              <label className="field merge-background-field">
                <span>Background image <span className="optional-label">OPTIONAL</span></span>
                <input
                  ref={backgroundImageInput}
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  disabled={merging}
                  onChange={(event) => {
                    const file = event.currentTarget.files?.[0] ?? null;
                    const extension = file?.name.split(".").pop()?.toLowerCase();
                    if (file && !BACKGROUND_IMAGE_TYPES.includes(file.type) &&
                      !["jpg", "jpeg", "png", "webp"].includes(extension ?? "")) {
                      setError("Choose a JPEG, PNG, or WebP image.");
                      event.currentTarget.value = "";
                      return;
                    }
                    if (file && file.size > MAX_BACKGROUND_IMAGE_BYTES) {
                      setError("Background images must be no larger than 20 MB.");
                      event.currentTarget.value = "";
                      return;
                    }
                    setError(null);
                    setBackgroundImage(file);
                  }}
                />
                <span className="merge-background-help">
                  {backgroundImage
                    ? backgroundImage.name
                    : "The default background is used if no image is selected. Your image appears behind the clip."}
                </span>
                {backgroundImage && (
                  <button
                    className="small-action"
                    type="button"
                    disabled={merging}
                    onClick={() => {
                      setBackgroundImage(null);
                      if (backgroundImageInput.current) backgroundImageInput.current.value = "";
                    }}
                  >
                    Use default background
                  </button>
                )}
              </label>
            </div>
            <div className="merge-submit-row">
              <button className="search-button" type="submit" disabled={merging || selectedIds.size === 0}>
                {merging ? "Downloading and rendering locally…" : "Download and merge selected"}
                {!merging && <span aria-hidden="true">→</span>}
              </button>
              {merging && (
                <p className="merge-progress" role="status">
                  Downloads and FFmpeg are running on this PC. Progress appears in the local worker terminal.
                </p>
              )}
            </div>
          </form>
        </section>
      )}

      {error && <p className="error-message" role="alert">{error}</p>}

      {result && (
        <section className="merge-result" aria-live="polite">
          <div className="merge-result-copy">
            <p className="eyebrow">LOCAL RENDER COMPLETE</p>
            <h2>{result.filename}</h2>
            <p>
              {result.video_count} {result.video_count === 1 ? "video" : "videos"} ·{" "}
              {result.width} × {result.height} · {result.fps} fps ·{" "}
              {result.crossfade_duration}s crossfade · {formatBytes(result.size_bytes)}
            </p>
          </div>
          <a className="download-button merge-download" href={`${LOCAL_MERGE_BASE}${result.download_url}`}>
            Save merged MP4
          </a>
        </section>
      )}

      <footer>Keep the local Python merge worker running while processing; its downloads come from the deployed scraper.</footer>
    </>
  );
}
