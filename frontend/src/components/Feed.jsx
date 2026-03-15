import { useCallback, useEffect, useState } from "react";
import client from "../api/client";
import useFeedTracker from "../hooks/useFeedTracker";
import useInfiniteScroll from "../hooks/useInfiniteScroll";
import ContentCard from "./ContentCard";

export default function Feed({
  userId,
  elasticity = 70,
  batchSize = 6,
  signalWeights = {},
}) {
  const [items, setItems] = useState([]);
  const [page, setPage] = useState(1);
  const [hasMore, setHasMore] = useState(true);
  const [sessionId] = useState(() => crypto.randomUUID());

  const { observe, unobserve, track, flush } = useFeedTracker(
    userId,
    sessionId
  );

  const fetchFeed = useCallback(
    async (pageNum) => {
      if (!userId) return;
      try {
        const res = await client.get(`/feed/${userId}`, {
          params: {
            page: pageNum,
            size: batchSize,
            elasticity,
            w_like: signalWeights.like ?? 3.0,
            w_share: signalWeights.share ?? 5.0,
            w_save: signalWeights.save ?? 3.0,
            w_skip: signalWeights.skip ?? -0.5,
            w_impression: signalWeights.impression ?? 0.0,
            w_view: signalWeights.view ?? 0.0,
            w_not_interested: signalWeights.not_interested ?? -2.0,
          },
        });
        const newItems = res.data.items || [];
        if (newItems.length < batchSize) setHasMore(false);
        setItems((prev) => (pageNum === 1 ? newItems : [...prev, ...newItems]));
      } catch (err) {
        console.error("Error fetching feed:", err);
      }
    },
    [userId, elasticity, batchSize, signalWeights]
  );

  // Reset feed when user or config changes
  useEffect(() => {
    if (userId) {
      setItems([]);
      setPage(1);
      setHasMore(true);
      flush();
      fetchFeed(1);
    }
  }, [userId, fetchFeed, flush]);

  const loadMore = useCallback(async () => {
    const nextPage = page + 1;
    setPage(nextPage);
    await fetchFeed(nextPage);
  }, [page, fetchFeed]);

  const { sentinelRef, loading } = useInfiniteScroll(loadMore, hasMore);

  const handleInteract = useCallback(
    (eventType, contentId) => {
      track(eventType, contentId);
    },
    [track]
  );

  if (!userId) {
    return (
      <div className="flex items-center justify-center h-64 text-gray-500">
        Selecciona un usuario para ver su feed personalizado
      </div>
    );
  }

  return (
    <div className="space-y-4 max-w-lg mx-auto">
      <div className="space-y-4">
        {items.map((item, index) => (
          <ContentCard
            key={`${item.content_id}-${index}`}
            item={item}
            index={index}
            observe={observe}
            unobserve={unobserve}
            onInteract={handleInteract}
          />
        ))}
      </div>

      <div ref={sentinelRef} className="h-10" />

      {loading && (
        <div className="flex justify-center py-4">
          <div className="w-6 h-6 border-2 border-gray-600 border-t-white rounded-full animate-spin" />
        </div>
      )}

      {!hasMore && items.length > 0 && (
        <p className="text-center text-gray-600 text-sm py-4">
          No hay más contenido
        </p>
      )}
    </div>
  );
}
