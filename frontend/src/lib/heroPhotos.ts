/**
 * High-res Unsplash photo (Unsplash License).
 * Friends gathered outdoors — generic photo-sharing hero at 4K width.
 */
const HERO_PHOTO_ID = "1529156069898-49953e39b3ac";

export function randomHeroUrl(): string {
  return (
    `https://images.unsplash.com/photo-${HERO_PHOTO_ID}` +
    `?auto=format&fit=crop&w=3840&h=2160&q=90`
  );
}
