// Elements the tutorial can highlight, and the scroll views that may have to move to show them.
import { useCallback, useEffect, useRef } from 'react';

const nodes = new Map<string, any>();
const refs = new Map<string, (node: any) => void>();

/** ref for an element the tutorial highlights: <View ref={tutorialRef('home-video')} collapsable={false}> */
export const tutorialRef = (id: string) => {
  let fn = refs.get(id);
  if (!fn) {
    fn = (node: any) => { if (node) nodes.set(id, node); else nodes.delete(id); };
    refs.set(id, fn);
  }
  return fn;
};

export interface Rect { x: number; y: number; w: number; h: number }

export const measureNode = (node: any): Promise<Rect | null> =>
  new Promise((resolve) => {
    if (!node?.measureInWindow) { resolve(null); return; }
    const t = setTimeout(() => resolve(null), 300);
    try {
      node.measureInWindow((x: number, y: number, w: number, h: number) => {
        clearTimeout(t);
        resolve(w > 0 && h > 0 ? { x, y, w, h } : null);
      });
    } catch { clearTimeout(t); resolve(null); }
  });

export const measureTarget = (id: string) => measureNode(nodes.get(id));

const scrollers = new Map<string, { move: (dy: number) => void; node: () => any }>();

/** Moves the scroll view of a screen by `dy` points. */
export const scrollScreenBy = (route: string, dy: number) => scrollers.get(route)?.move(dy);

/** Visible area of that scroll view (elements scrolled out of it are not on screen). */
export const measureScroller = async (route: string): Promise<Rect | null> => {
  const v = scrollers.get(route)?.node();
  if (!v) return null;
  return measureNode(v.measureInWindow ? v : v.getNativeScrollRef?.() ?? v.getScrollableNode?.());
};

/** Props for the ScrollView / FlatList of a screen, so the tutorial can bring its elements into view. */
export const useTutorialScroll = (route: string) => {
  const ref = useRef<any>(null);
  const offset = useRef(0);
  useEffect(() => {
    const move = (dy: number) => {
      const y = Math.max(0, offset.current + dy);
      const v = ref.current;
      if (v?.scrollToOffset) v.scrollToOffset({ offset: y, animated: false });
      else v?.scrollTo?.({ y, animated: false });
    };
    const entry = { move, node: () => ref.current };
    scrollers.set(route, entry);
    return () => { if (scrollers.get(route) === entry) scrollers.delete(route); };
  }, [route]);
  const onScroll = useCallback((e: any) => { offset.current = e.nativeEvent.contentOffset.y; }, []);
  return { ref, onScroll, scrollEventThrottle: 32 };
};
