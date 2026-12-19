import asyncio
import json
import logging
import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from livekit import agents, rtc
from livekit.agents import AgentServer, inference
from livekit.agents.stt import SpeechEventType


WORKER_FILE = Path(__file__).resolve()
PROJECT_ROOT = next(
    (
        parent
        for parent in WORKER_FILE.parents
        if (parent / "app" / "voice" / "worker.py").is_file()
    ),
    WORKER_FILE.parent,
)
load_dotenv(PROJECT_ROOT / ".env")


logger = logging.getLogger("aivue.voice")

AGENT_NAME = "aivue-voice"
VOICE_TTS_TOPIC = "aivue.voice.tts"
VOICE_STT_TOPIC = "aivue.voice.stt"

TTS_MODEL = os.getenv("LIVEKIT_TTS_MODEL", "cartesia/sonic-3")
TTS_VOICE = os.getenv(
    "LIVEKIT_TTS_VOICE",
    "9626c31c-bec5-4cca-baa8-f8ba9e84c8bc",
)
TTS_LANGUAGE = os.getenv("LIVEKIT_TTS_LANGUAGE", "en")

STT_MODEL = os.getenv("LIVEKIT_STT_MODEL", "deepgram/nova-3")
STT_LANGUAGE = os.getenv("LIVEKIT_STT_LANGUAGE", "en-IN")
STT_SAMPLE_RATE = 16000

AUDIO_SAMPLE_RATE = 44100
MAX_QUEUE_SIZE = 128
MAX_TRANSCRIPT_CHARS = 10000


server = AgentServer()


async def publish_audio(stream, audio_source):
    """Forward synthesized TTS frames into the LiveKit room."""

    frame_count = 0

    try:
        async for audio_event in stream:
            frame_count += 1

            if frame_count == 1:
                logger.info("[VOICE DEBUG] First TTS audio frame received")

            await audio_source.capture_frame(audio_event.frame)

        if frame_count == 0:
            logger.warning("[VOICE DEBUG] TTS stream ended without audio frames")
        else:
            logger.info(
                "[VOICE DEBUG] TTS stream completed | frames=%s",
                frame_count,
            )

    except Exception:
        logger.exception("[VOICE DEBUG] TTS audio generation failed")
        raise


@server.rtc_session(agent_name=AGENT_NAME)
async def voice_worker(ctx: agents.JobContext):
    room = ctx.room
    message_queue = asyncio.Queue(maxsize=MAX_QUEUE_SIZE)

    active_messages = {}
    stt_tasks = {}
    audio_source = None

    async def close_tts_stream(stream):
        try:
            await stream.aclose()
        except Exception:
            logger.exception("Failed to close interrupted TTS stream")

    async def publish_stt_event(
        event_type: str,
        participant_identity: str,
        *,
        text: str = "",
        utterance_id: str | None = None,
    ):
        """Send STT status/transcripts only to the candidate who spoke."""

        payload = {
            "type": event_type,
            "text": text,
        }

        if utterance_id:
            payload["utterance_id"] = utterance_id

        await room.local_participant.publish_data(
            json.dumps(payload, ensure_ascii=False),
            reliable=(event_type == "final_transcript"),
            destination_identities=[participant_identity],
            topic=VOICE_STT_TOPIC,
        )

    async def consume_stt_events(stt_stream, participant_identity: str):
        """Aggregate STT segments and emit one final transcript per utterance."""

        final_segments = []

        try:
            async for event in stt_stream:
                if event.type == SpeechEventType.START_OF_SPEECH:
                    final_segments.clear()
                    await publish_stt_event(
                        "speech_started",
                        participant_identity,
                    )
                    continue

                if event.type == SpeechEventType.INTERIM_TRANSCRIPT:
                    if event.alternatives:
                        interim_text = event.alternatives[0].text.strip()
                        if interim_text:
                            await publish_stt_event(
                                "interim_transcript",
                                participant_identity,
                                text=interim_text[:MAX_TRANSCRIPT_CHARS],
                            )
                    continue

                if event.type == SpeechEventType.FINAL_TRANSCRIPT:
                    if event.alternatives:
                        final_text = event.alternatives[0].text.strip()
                        if final_text:
                            final_segments.append(final_text)
                    continue

                if event.type == SpeechEventType.END_OF_SPEECH:
                    # LiveKit documents the END_OF_SPEECH alternative as the
                    # combined final transcript when the provider supplies it.
                    end_text = ""
                    if event.alternatives:
                        end_text = event.alternatives[0].text.strip()

                    transcript = end_text or " ".join(final_segments)
                    transcript = transcript.strip()
                    final_segments.clear()

                    if not transcript:
                        continue

                    utterance_id = str(uuid4())
                    logger.info(
                        "[STT] Final transcript | participant=%s | chars=%s | id=%s",
                        participant_identity,
                        len(transcript),
                        utterance_id,
                    )

                    await publish_stt_event(
                        "final_transcript",
                        participant_identity,
                        text=transcript[:MAX_TRANSCRIPT_CHARS],
                        utterance_id=utterance_id,
                    )

        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception(
                "[STT] Transcript event consumer failed for %s",
                participant_identity,
            )
            raise
        finally:
            await stt_stream.aclose()

    async def process_candidate_audio_track(track, participant):
        participant_identity = participant.identity
        audio_stream = rtc.AudioStream(
            track,
            sample_rate=STT_SAMPLE_RATE,
            num_channels=1,
        )
        stt_stream = stt.stream()
        consumer_task = asyncio.create_task(
            consume_stt_events(stt_stream, participant_identity)
        )

        logger.info(
            "[STT] Started microphone transcription | participant=%s | track=%s",
            participant_identity,
            track.sid,
        )

        try:
            async for audio_event in audio_stream:
                if consumer_task.done():
                    # Propagate an STT failure instead of silently continuing to
                    # consume microphone frames without a transcription consumer.
                    await consumer_task
                    break

                stt_stream.push_frame(audio_event.frame)

            stt_stream.end_input()
            await consumer_task

        except asyncio.CancelledError:
            consumer_task.cancel()
            await asyncio.gather(consumer_task, return_exceptions=True)
            raise
        except Exception:
            logger.exception(
                "[STT] Audio track processing failed | participant=%s",
                participant_identity,
            )
            consumer_task.cancel()
            await asyncio.gather(consumer_task, return_exceptions=True)
        finally:
            await audio_stream.aclose()
            logger.info(
                "[STT] Stopped microphone transcription | participant=%s | track=%s",
                participant_identity,
                track.sid,
            )

    # Subscribe to TTS commands from the frontend.
    @room.on("data_received")
    def on_data_received(packet):
        if packet.topic != VOICE_TTS_TOPIC:
            return

        participant = packet.participant

        # Only accept commands from the candidate participant.
        if (
            participant is None
            or not participant.identity.startswith("candidate-")
        ):
            logger.warning("Ignored voice command from unauthorized participant")
            return

        try:
            payload = json.loads(packet.data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            logger.warning("Received invalid voice data")
            return

        event_type = payload.get("type")

        logger.info(
            "[VOICE DEBUG] Packet received | participant=%s | type=%s | "
            "message_id=%s | sequence=%s",
            participant.identity,
            event_type,
            payload.get("message_id"),
            payload.get("sequence"),
        )

        # Stop unfinished speech when the candidate starts a new turn.
        if event_type == "interrupt":
            logger.info("[VOICE] Interrupt received")

            if audio_source is not None:
                audio_source.clear_queue()

            while not message_queue.empty():
                try:
                    message_queue.get_nowait()
                    message_queue.task_done()
                except asyncio.QueueEmpty:
                    break

            for message in list(active_messages.values()):
                message["interrupted"] = True
                message["consumer"].cancel()
                asyncio.create_task(close_tts_stream(message["stream"]))

            active_messages.clear()
            logger.info("[VOICE] Previous speech interrupted")
            return

        if event_type not in {
            "message_start",
            "speech_segment",
            "message_end",
        }:
            return

        try:
            message_queue.put_nowait(payload)
        except asyncio.QueueFull:
            logger.error("Voice event queue is full; dropping event")

    # Subscribe only to candidate audio tracks. Do not feed the agent's own
    # interviewer TTS track back into STT.
    @room.on("track_subscribed")
    def on_track_subscribed(track, publication, participant):
        if participant is None or not participant.identity.startswith("candidate-"):
            return

        if track.kind != rtc.TrackKind.KIND_AUDIO:
            return

        track_key = publication.sid
        existing_task = stt_tasks.get(track_key)
        if existing_task and not existing_task.done():
            return

        task = asyncio.create_task(
            process_candidate_audio_track(track, participant)
        )
        stt_tasks[track_key] = task

        def remove_finished_task(done_task, key=track_key):
            if stt_tasks.get(key) is done_task:
                stt_tasks.pop(key, None)

            if done_task.cancelled():
                return

            error = done_task.exception()
            if error:
                logger.error(
                    "[STT] Track task ended with an error | track=%s",
                    key,
                    exc_info=(type(error), error, error.__traceback__),
                )

        task.add_done_callback(remove_finished_task)

    @room.on("track_unsubscribed")
    def on_track_unsubscribed(track, publication, participant):
        task = stt_tasks.pop(publication.sid, None)
        if task and not task.done():
            task.cancel()

    # Prepare media and inference objects before connecting. The room can emit
    # track_subscribed during ctx.connect(), so the STT object must already exist.
    audio_source = rtc.AudioSource(
        sample_rate=AUDIO_SAMPLE_RATE,
        num_channels=1,
    )
    audio_track = rtc.LocalAudioTrack.create_audio_track(
        "interviewer-voice",
        audio_source,
    )

    # LiveKit Inference services. Neither LLM nor AgentSession is created here.
    tts = inference.TTS(
        model=TTS_MODEL,
        voice=TTS_VOICE,
        language=TTS_LANGUAGE,
        sample_rate=AUDIO_SAMPLE_RATE,
        extra_kwargs={
            "max_buffer_delay_ms": 0,
        },
    )
    stt = inference.STT(
        model=STT_MODEL,
        language=STT_LANGUAGE,
        sample_rate=STT_SAMPLE_RATE,
        # Wait for 2 seconds of silence before finalizing an utterance.
        # This prevents normal thinking pauses from submitting partial answers.
        extra_kwargs={
            "endpointing": int(os.getenv("LIVEKIT_STT_ENDPOINTING_MS", "2000")),
            "interim_results": True,
            "vad_events": True,
        },
    )

    # Subscribe to remote audio only; candidate microphone tracks are the STT input.
    await ctx.connect(auto_subscribe=agents.AutoSubscribe.AUDIO_ONLY)
    logger.info("Connected to voice room: %s", room.name)

    await room.local_participant.publish_track(audio_track)

    logger.info(
        "Voice worker ready | TTS=%s | STT=%s | STT language=%s",
        TTS_MODEL,
        STT_MODEL,
        STT_LANGUAGE,
    )

    try:
        while True:
            event = await message_queue.get()

            try:
                event_type = event["type"]
                message_id = event.get("message_id")

                if not isinstance(message_id, str) or not message_id:
                    continue

                if event_type == "message_start":
                    logger.info(
                        "[VOICE DEBUG] Starting TTS stream | message_id=%s",
                        message_id,
                    )

                    if message_id in active_messages:
                        continue

                    stream = tts.stream()
                    consumer = asyncio.create_task(
                        publish_audio(stream, audio_source)
                    )

                    active_messages[message_id] = {
                        "stream": stream,
                        "consumer": consumer,
                        "last_sequence": 0,
                        "interrupted": False,
                    }
                    continue

                message = active_messages.get(message_id)
                if message is None:
                    logger.warning(
                        "Received %s without message_start: %s",
                        event_type,
                        message_id,
                    )
                    continue

                if event_type == "speech_segment":
                    text = event.get("text")
                    sequence = event.get("sequence")

                    if not isinstance(text, str) or not text.strip():
                        continue

                    if len(text) > 5000:
                        logger.warning("Rejected oversized speech segment")
                        continue

                    if not isinstance(sequence, int) or sequence < 1:
                        continue

                    if sequence <= message["last_sequence"]:
                        continue

                    logger.info(
                        "[VOICE DEBUG] Sending text to TTS | message_id=%s | "
                        "sequence=%s | characters=%s",
                        message_id,
                        sequence,
                        len(text),
                    )

                    message["last_sequence"] = sequence
                    message["stream"].push_text(text)
                    continue

                if event_type == "message_end":
                    active_messages.pop(message_id, None)
                    message["stream"].end_input()

                    try:
                        await message["consumer"]
                    except asyncio.CancelledError:
                        if not message.get("interrupted", False):
                            raise
                        logger.info("[VOICE] Message %s interrupted", message_id)
                    except Exception:
                        logger.exception("TTS failed for message %s", message_id)

            finally:
                message_queue.task_done()

    finally:
        logger.info("Shutting down voice worker")

        for task in list(stt_tasks.values()):
            task.cancel()
        if stt_tasks:
            await asyncio.gather(*stt_tasks.values(), return_exceptions=True)

        for message in active_messages.values():
            message["stream"].end_input()

        consumers = [
            message["consumer"]
            for message in active_messages.values()
        ]
        if consumers:
            await asyncio.gather(*consumers, return_exceptions=True)

        await tts.aclose()


if __name__ == "__main__":
    agents.cli.run_app(server)