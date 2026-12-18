import asyncio
import json
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from livekit import agents, rtc
from livekit.agents import AgentServer, inference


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
VOICE_TOPIC = "aivue.voice.tts"

TTS_MODEL = os.getenv("LIVEKIT_TTS_MODEL", "cartesia/sonic-3")
TTS_VOICE = os.getenv(
    "LIVEKIT_TTS_VOICE",
    "9626c31c-bec5-4cca-baa8-f8ba9e84c8bc",
)
TTS_LANGUAGE = os.getenv("LIVEKIT_TTS_LANGUAGE", "en")

AUDIO_SAMPLE_RATE = 44100
MAX_QUEUE_SIZE = 128


server = AgentServer()


async def publish_audio(stream, audio_source):
    """Forward synthesized TTS frames into the LiveKit room."""

    frame_count = 0

    try:
        async for audio_event in stream:
            frame_count += 1

            if frame_count == 1:
                logger.info(
                    "[VOICE DEBUG] First TTS audio frame received"
                )

            await audio_source.capture_frame(audio_event.frame)

        if frame_count == 0:
            logger.warning(
                "[VOICE DEBUG] TTS stream ended without audio frames"
            )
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
    audio_source = None


    async def close_tts_stream(stream):
        try:
            await stream.aclose()
        except Exception:
            logger.exception("Failed to close interrupted TTS stream")

    # Subscribe to text commands before connecting to the room.
    @room.on("data_received")
    def on_data_received(packet):
        if packet.topic != VOICE_TOPIC:
            return

        participant = packet.participant

        # Only accept commands from our candidate participant.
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



        logger.info(
            "[VOICE DEBUG] Packet received | participant=%s | type=%s | "
            "message_id=%s | sequence=%s",
            participant.identity,
            payload.get("type"),
            payload.get("message_id"),
            payload.get("sequence"),
        )




        event_type = payload.get("type")


        # Stop unfinished speech when the candidate starts a new turn.
        if event_type == "interrupt":

            logger.info("[VOICE] Interrupt received")

            # Discard audio already buffered for playback.
            if audio_source is not None:
                audio_source.clear_queue()

            # Discard speech commands waiting in the worker queue.
            while not message_queue.empty():
                try:
                    message_queue.get_nowait()
                    message_queue.task_done()
                except asyncio.QueueEmpty:
                    break

            # Cancel currently active TTS streams.
            for message in list(active_messages.values()):

                message["interrupted"] = True

                message["consumer"].cancel()

                asyncio.create_task(
                    close_tts_stream(message["stream"])
                )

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

    await ctx.connect()

    logger.info("Connected to voice room: %s", room.name)

    # Publish one audio track for the interviewer.
    audio_source = rtc.AudioSource(
        sample_rate=AUDIO_SAMPLE_RATE,
        num_channels=1,
    )

    audio_track = rtc.LocalAudioTrack.create_audio_track(
        "interviewer-voice",
        audio_source,
    )

    await room.local_participant.publish_track(audio_track)

    # LiveKit Inference TTS. No LLM or AgentSession is created.
    tts = inference.TTS(
        model=TTS_MODEL,
        voice=TTS_VOICE,
        language=TTS_LANGUAGE,
        sample_rate=AUDIO_SAMPLE_RATE,
        extra_kwargs={
            "max_buffer_delay_ms": 0,
        },
    )

    active_messages = {}

    logger.info(
        "Voice worker ready. Model=%s, language=%s",
        TTS_MODEL,
        TTS_LANGUAGE,
    )

    try:
        while True:
            event = await message_queue.get()

            event_type = event["type"]
            message_id = event.get("message_id")

            if not isinstance(message_id, str) or not message_id:
                continue

            # Begin one TTS stream for this assistant message.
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

            # Push each sentence into the same message stream.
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

            # Finish this message's TTS stream.
            elif event_type == "message_end":
                active_messages.pop(message_id, None)

                message["stream"].end_input()

                try:
                    await message["consumer"]

                except asyncio.CancelledError:
                    if not message.get("interrupted", False):
                        raise

                    logger.info(
                        "[VOICE] Message %s interrupted",
                        message_id,
                    )

                except Exception:
                    logger.exception(
                        "TTS failed for message %s",
                        message_id,
                    )

    finally:
        logger.info("Shutting down voice worker")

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
