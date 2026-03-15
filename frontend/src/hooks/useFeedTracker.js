import { useCallback, useEffect, useRef } from "react";
import client from "../api/client";

const generateId = () => crypto.randomUUID();

const FLUSH_INTERVAL_MS = 3000;

/**
 * Hook that tracks content visibility and user interactions.
 * Uses IntersectionObserver to detect impressions/views/skips.
 * Buffers events and flushes to backend every 3 seconds.
 */
export default function useFeedTracker(userId, sessionId) {
  const bufferRef = useRef([]);
  const timersRef = useRef(new Map()); // contentId -> { startTime }
  const observerRef = useRef(null);
  const flushIntervalRef = useRef(null);

  const addEvent = useCallback(
    (eventType, contentId, metadata = {}) => {
      if (!userId) return;

      bufferRef.current.push({
        event_id: generateId(),
        user_id: userId,
        content_id: contentId,
        event_type: eventType,
        timestamp: Date.now(),
        metadata: {
          ...metadata,
          source: "for_you_feed",
          device: "web",
          session_id: sessionId,
        },
      });
    },
    [userId, sessionId]
  );

  const flush = useCallback(async () => {
    if (bufferRef.current.length === 0) return;

    const events = [...bufferRef.current];
    bufferRef.current = [];

    try {
      await client.post("/events/batch", { events });
    } catch {
      // Re-queue failed events
      bufferRef.current = [...events, ...bufferRef.current];
    }
  }, []);

  // Periodic flush
  useEffect(() => {
    flushIntervalRef.current = setInterval(flush, FLUSH_INTERVAL_MS);
    return () => clearInterval(flushIntervalRef.current);
  }, [flush]);

  // Flush on visibility change and before unload
  useEffect(() => {
    const handleVisibility = () => {
      if (document.hidden) flush();
    };
    const handleUnload = () => flush();

    document.addEventListener("visibilitychange", handleVisibility);
    window.addEventListener("beforeunload", handleUnload);

    return () => {
      document.removeEventListener("visibilitychange", handleVisibility);
      window.removeEventListener("beforeunload", handleUnload);
    };
  }, [flush]);

  // IntersectionObserver
  useEffect(() => {
    observerRef.current = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          const contentId = entry.target.dataset.contentId;
          if (!contentId) continue;

          if (entry.isIntersecting && entry.intersectionRatio >= 0.5) {
            // Card became visible
            if (!timersRef.current.has(contentId)) {
              timersRef.current.set(contentId, { startTime: Date.now() });
              addEvent("impression", contentId, {
                scroll_position: entry.target.dataset.position,
              });
            }
          } else {
            // Card left viewport
            const timer = timersRef.current.get(contentId);
            if (timer) {
              const duration = Date.now() - timer.startTime;
              timersRef.current.delete(contentId);

              addEvent("view", contentId, {
                watch_duration_ms: duration,
                video_duration_ms: parseInt(
                  entry.target.dataset.durationMs || "20000"
                ),
              });

              if (duration < 1000) {
                addEvent("skip", contentId);
              }
            }
          }
        }
      },
      { threshold: [0, 0.5, 1.0] }
    );

    return () => {
      if (observerRef.current) {
        observerRef.current.disconnect();
      }
    };
  }, [addEvent]);

  const observe = useCallback((element) => {
    if (element && observerRef.current) {
      observerRef.current.observe(element);
    }
  }, []);

  const unobserve = useCallback((element) => {
    if (element && observerRef.current) {
      observerRef.current.unobserve(element);
    }
  }, []);

  const track = useCallback(
    (eventType, contentId, metadata = {}) => {
      addEvent(eventType, contentId, metadata);
    },
    [addEvent]
  );

  return { observe, unobserve, track, flush };
}
