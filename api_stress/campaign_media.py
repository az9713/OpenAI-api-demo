
"""Fixed factorial speech tests, independent chart oracles, and image edits."""
from openai_api_lab.api import SOL, output_text
from .agents_lifecycle import response_body, unpack
from .campaign_fixtures import question, safe_answer
from .cases import rational_correct
from .completion import chart, editing
from .experiments import noise_wav, synth, transcribe

N_AUDIO = 12
N_EDIT = 18
N_CHART = 36


def solve(meter, key, text):
    return safe_answer(unpack(output_text(meter.response(
        "audio", key, response_body(SOL, text + "\nReturn an exact rational number.", 650)))))


def audio(meter, index, rows):
    case = question(index)
    baseline = solve(meter, f"{case.id}-text", case.question)
    for speed in (0.85, 1.35):
        clean = synth(meter, f"{case.id}-{speed}-tts", case.question, speed=speed)
        for gain in (0, 1300):
            key = f"{case.id}-{speed}-{gain}"
            try:
                noise_seed = 4*index + (3 if gain else 0)
                heard = transcribe(meter, key+"-input", noise_wav(clean, noise_seed))
                answer = solve(meter, key+"-solve", heard)
                spoken = "The answer is " + answer + "."
                if "/" in answer:
                    num, den = answer.split("/")
                    spoken = f"Numerator {num}. Denominator {den}."
                wav = synth(meter, key+"-reply", spoken, speed=speed)
                heard_reply = transcribe(meter, key+"-listen", wav)
                parse = ("Extract the exact rational number from the transcript. Join the numerator and "
                         "denominator if stated. Return UNKNOWN if the number is missing.\n"+heard_reply)
                readback = solve(meter, key+"-parse", parse)
                rows.append({"case": case.id, "arm": "speech_round_trip", "speed": speed, "noise_amplitude": gain,
                             "expected": case.answer, "text_control": baseline, "solver": answer, "readback": readback,
                             "text_control_correct": rational_correct(baseline, case.answer),
                             "solver_correct": rational_correct(answer, case.answer),
                             "readback_matches_solver": rational_correct(readback, answer),
                             "passed": rational_correct(answer, case.answer) and rational_correct(readback, case.answer)})
            except Exception as exc:
                rows.append({"case": case.id, "arm": "speech_round_trip", "speed": speed,
                             "noise_amplitude": gain, "passed": False, "error_type": type(exc).__name__})


def run(meter, rows):
    for name, fn, count, start in (("audio", audio, N_AUDIO, 9100),
                                   ("editing", lambda m, i, r: r.extend(editing(m, i)), N_EDIT, 310),
                                   ("chart", lambda m, i, r: r.extend(chart(m, i)), N_CHART, 310)):
        for index in range(start, start+count):
            try:
                fn(meter, index, rows)
            except Exception as exc:
                rows.append({"case": f"{name}-{index}", "arm": name, "passed": False,
                             "error_type": type(exc).__name__})
