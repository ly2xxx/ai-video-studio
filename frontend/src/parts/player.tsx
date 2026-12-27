import { type RefObject, useState } from "react";

import { useCaptions, useDownload, useFilmLinks } from "../api/queries";
import { Problem } from "./problem";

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

  if (links.isPending) return <p role="status">Opening the film</p>;
  if (links.isError) {
    return <Problem error={links.error} what="The film can't be played" onRetry={() => void links.refetch()} />;
  }

  /** The link lasts an hour. After that a new one takes its place, and the film goes on where it was. */
  async function renew() {
    const video = player.current;
    if (!video || !links.data || Date.parse(links.data.expires_at) > Date.now()) {
      setBroken(true);
      return;
    }
    const at = video.currentTime;
    const { isSuccess } = await links.refetch();
    if (!isSuccess) setBroken(true);
    else video.addEventListener("loadedmetadata", () => (video.currentTime = at), { once: true });
  }

  return (
    <div className="player">
      <video
        ref={player}
        controls
        preload="metadata"
        src={links.data.video_url}
        onTimeUpdate={(event) => onTime(event.currentTarget.currentTime)}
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
