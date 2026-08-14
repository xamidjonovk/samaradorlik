import assert from "node:assert/strict";
import test from "node:test";

import {
  shouldPollTranscript,
  shouldRetryTranscriptTransport,
  transcriptMessage,
} from "../src/lib/meetingTranscriptErrors.ts";

test("425 processing response never becomes a terminal timeout", () => {
  assert.equal(shouldPollTranscript(425), true);
  assert.equal(transcriptMessage(425, "processing").tone, "info");
});

test("only transient transport failures get a bounded automatic retry", () => {
  assert.equal(shouldRetryTranscriptTransport(500, 1), true);
  assert.equal(shouldRetryTranscriptTransport(null, 2), true);
  assert.equal(shouldRetryTranscriptTransport(500, 3), false);
  assert.equal(shouldRetryTranscriptTransport(422, 1), false);
});

test("permanent audio failures preserve a useful recovery message", () => {
  const silent = transcriptMessage(422, "Transcription failed: audio_silent");
  assert.equal(silent.title, "Audioda nutq aniqlanmadi.");
  assert.equal(silent.canRetry, false);

  const empty = transcriptMessage(422, "Transcription failed: openai_empty_response");
  assert.equal(empty.canRetry, true);
});
