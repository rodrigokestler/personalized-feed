import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Hook for infinite scrolling. Triggers loadMore when user scrolls to 80% of content.
 */
export default function useInfiniteScroll(loadMore, hasMore) {
  const [loading, setLoading] = useState(false);
  const sentinelRef = useRef(null);

  const handleIntersect = useCallback(
    async (entries) => {
      const entry = entries[0];
      if (entry.isIntersecting && hasMore && !loading) {
        setLoading(true);
        await loadMore();
        setLoading(false);
      }
    },
    [loadMore, hasMore, loading]
  );

  useEffect(() => {
    const observer = new IntersectionObserver(handleIntersect, {
      rootMargin: "200px",
    });

    if (sentinelRef.current) {
      observer.observe(sentinelRef.current);
    }

    return () => observer.disconnect();
  }, [handleIntersect]);

  return { sentinelRef, loading };
}
