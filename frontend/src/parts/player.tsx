import { type RefObject, useRef, useState } from "react";

import { useCaptions, useDownload, useFilmLinks } from "../api/queries";
import { Problem } from "./problem";

/** A second stop this near to the last one, in seconds of the film and in milliseconds, means that a new link doesn't
 *  help. */
const SAME_PLACE = 5;
const SAME_TIME = 60_000;

interface Props {
  readonly runId: string;
  readonly player: RefObject<HTMLVideoElement | null>;
  readonly onTime: (seconds: number) => void;
}

export function Player({ runId, player, onTime }: Props) {
  const links = useFilmLinks(runId);
  const captions = useCaptions(runId);
  const download = useDownload(runId);
  const [broken, setBroken] = useState(false);
  const renewed = useRef<{ readonly place: number; readonly time: number } | null>(null);
  /** Where to go on once the new film is there. Until then the browser says 0. */
  const goOnAt = useRef<number | null>(null);
  const asking = useRef(false);

  if (links.isPending) return <p role="status">Opening the film</p>;
  if (links.isError) {
    return <Problem error={links.error} what="The film can't be played" onRetry={() => void links.refetch()} />;
  }

  /** The link lasts an hour, or less when the studio's own credentials end sooner. Then a new one takes its place, and
   *  the film goes on where it was. */
  async function renew() {
    const video = player.current;
    if (!video || !links.data || asking.current) return;
    const [place, time, last] = [goOnAt.current ?? video.currentTime, Date.now(), renewed.current];
    if (last && Math.abs(place - last.place) < SAME_PLACE && time - last.time < SAME_TIME) {
      setBroken(true);
      return;
    }
    renewed.current = { place, time };
    goOnAt.current = place;
    asking.current = true;
    const { data, isSuccess } = await links.refetch();
    asking.current = false;
    if (!isSuccess) setBroken(true);
    else if (data.video_url === links.data.video_url) video.load(); // signed in the same second: the page sees no change
  }

  function goOn(video: HTMLVideoElement) {
    if (goOnAt.current !== null) video.currentTime = goOnAt.current;
    goOnAt.current = null;
  }

  return (
    <div className="player">
      <video
        ref={player}
        controls
        preload="metadata"
        src={links.data.video_url}
        onTimeUpdate={(event) => onTime(event.currentTarget.currentTime)}
        onLoadedMetadata={(event) => goOn(event.currentTarget)}
        onError={() => void renew()}
      >
        <track
          key={captions.dataUpdatedAt}
          default
          kind="captions"
          srcLang="en"
          label="Captions"
          src={captions.data && asAddress(captions.data)}
        />
      </video>
      {broken && (
        <div className="problem" role="alert">
          <p>
            <strong>The film can't be played. </strong>Its file couldn't be read from the studio's storage.
          </p>
        </div>
      )}
      {download.isError && <Problem error={download.error} what="The film can't be downloaded" />}
      <button type="button" className="second" disabled={download.isPending} onClick={() => download.mutate()}>
        Download the film
      </button>
    </div>
  );
}

/** A track can't send the studio's token, so the captions are read first and given to it as an address. */
const asAddress = (captions: string) => `data:text/vtt;charset=utf-8,${encodeURIComponent(captions)}`;
