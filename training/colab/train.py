"""PAYDA Qwen3 • eğitim ve modelden bağımsız çıktı denetimi."""

import argparse
import csv
import json
import math
import os
import random
import statistics
import time
from collections import Counter
from contextlib import nullcontext
from importlib.metadata import version
from pathlib import Path

from corpus import check, digest, load, number, support, valid_math

BASE = "Qwen/Qwen3-8B"
REVISION = "b968826d9c46dd6066d109eabc6255188de91218"
SEED = 4721
MAX_LEN = 768


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf8")
    os.replace(tmp, path)


def encode(tok, row):
    m = row["messages"]
    # Aynı düşünmesiz Qwen3 önekiyle öğret. Yalnız asistan JSON'u ve yanıt sonu kayba girer.
    prefix = tok.apply_chat_template(
        m[:2], tokenize=False, add_generation_prompt=True, enable_thinking=False
    )
    check(
        "<|im_start|>assistant" in prefix and prefix.endswith("<think>\n\n</think>\n\n"),
        "Qwen3 şablonu değişti",
    )
    prompt = tok.encode(prefix, add_special_tokens=False)
    answer = tok.encode(m[2]["content"], add_special_tokens=False)
    check(tok.eos_token_id not in answer and answer and tok.eos_token_id is not None, "yanıt sonu")
    ids = prompt + answer + [tok.eos_token_id]
    check(len(ids) <= MAX_LEN, f"{row['id']} {len(ids)} token • kırpma yapılmadı")
    return {
        "input_ids": ids,
        "attention_mask": [1] * len(ids),
        "labels": [-100] * len(prompt) + answer + [tok.eos_token_id],
    }


def tokenize(tok, rows):
    enc = [encode(tok, r) for r in rows]
    lengths = [len(r["input_ids"]) for r in enc]
    return enc, {
        "longest": max(lengths),
        "median": statistics.median(lengths),
        "bins_64_upper": dict(sorted(Counter(64 * math.ceil(n / 64) for n in lengths).items())),
    }


def token_source(local=None):
    from transformers import AutoTokenizer

    if local:
        tok = AutoTokenizer.from_pretrained(local, local_files_only=True)
    else:
        tok = AutoTokenizer.from_pretrained(BASE, revision=REVISION, trust_remote_code=False)
    if tok.pad_token_id is None:
        tok.pad_token = tok.eos_token
    return tok


def assess(row, text):
    value = None
    try:
        got = json.loads(text)
        if row["task"] == "repair":
            support(got, json.loads(row["messages"][1]["content"]))
            return True, None, ""
        gold = json.loads(row["messages"][2]["content"])
        try:
            value = (
                number(got.get("cevap", "")) == number(gold["cevap"]) if isinstance(got, dict) else False
            )
        except (ValueError, ZeroDivisionError):
            value = False
        valid_math(got)
        ok = got["durum"] == gold["durum"] and value
        return ok, value, "" if ok else "durum / değer"
    except (KeyError, ValueError, ZeroDivisionError, TypeError, AttributeError) as exc:
        return False, value, str(exc)[:120]


def probe(model, tok, rows, dest, name, limit=320):
    import torch

    model.eval()
    device = model.get_input_embeddings().weight.device
    results = []
    amp = (
        torch.autocast("cuda", dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16)
        if device.type == "cuda"
        else nullcontext()
    )
    with torch.inference_mode(), amp:
        for i, row in enumerate(rows):
            prompt = tok.apply_chat_template(
                row["messages"][:2], tokenize=False, add_generation_prompt=True, enable_thinking=False
            )
            ids = tok(prompt, return_tensors="pt", add_special_tokens=False).to(device)
            if device.type == "cuda":
                torch.cuda.synchronize()
            then = time.perf_counter()
            gen = model.generate(
                **ids,
                max_new_tokens=limit,
                do_sample=False,
                temperature=None,
                top_k=None,
                top_p=None,
                use_cache=True,
                pad_token_id=tok.pad_token_id,
                eos_token_id=tok.eos_token_id,
            )
            answer = gen[0, ids.input_ids.shape[1] :].tolist()
            seconds = round(time.perf_counter() - then, 3)
            text = tok.decode(answer, skip_special_tokens=True).strip()
            ok, num, err = assess(row, text)
            if tok.eos_token_id not in answer:
                ok, num, err = False, False, "yanıt yarım"
            item = {
                "id": row["id"],
                "task": row["task"],
                "response": text,
                "ok": ok,
                "numeric": num,
                "error": err,
                "seconds": seconds,
            }
            results.append(item)
            if (i + 1) % 8 == 0:
                print(name, i + 1, "/", len(rows), flush=True)
            save(dest / f"{name}.json", results)
    times = sorted(r["seconds"] for r in results)
    solve = [r for r in results if r["task"] == "solve"]
    hints = [r for r in results if r["task"] == "repair"]
    return {
        "total_math": len(solve),
        "math_strict": sum(x["ok"] for x in solve),
        "math_value": sum(bool(x["numeric"]) for x in solve),
        "total_hints": len(hints),
        "hint_format": sum(x["ok"] for x in hints),
        "median_seconds": round(statistics.median(times), 3),
        "p95_seconds": times[math.ceil(0.95 * len(times)) - 1],
    }


def review(rows, out):
    # Karışık sıra, model ismi incelemecinin tablosunda yer almıyor.
    items = []
    for name in ["base", "candidate"]:
        results = json.loads((out / f"{name}.json").read_text("utf8"))
        for r, row in zip(results, rows, strict=True):
            check(r["id"] == row["id"], "tahmin sırası")
            if r["task"] != "repair":
                continue
            x = json.loads(row["messages"][1]["content"])
            items.append(
                (
                    name,
                    {
                        "soru": x["soru"],
                        "yanlis": x["seçilen_yanlış"],
                        "dogru": x["doğru"],
                        "uretilen": r["response"],
                        "olasi_yorum": json.loads(row["messages"][2]["content"])["note"],
                        "icerik_0_1_2": "",
                        "ogrenciye_uygun_0_1": "",
                    },
                )
            )
    random.Random(721).shuffle(items)
    with (out / "inceleme.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        w = csv.writer(handle, delimiter=";")
        w.writerow(["sira", *items[0][1]])
        for i, (_, obj) in enumerate(items, 1):
            w.writerow(
                [
                    i,
                    *[
                        ("'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v)
                        for v in obj.values()
                    ],
                ]
            )
    save(out / "inceleme_esleme.json", {i: k for i, (k, _) in enumerate(items, 1)})


def run(a):
    if a.tokens:
        tok = token_source(a.tokenizer)
        for rows in load():
            _, hist = tokenize(tok, rows)
            print("Token sayıları", hist)
        return
    import torch
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import (
        AutoModelForCausalLM,
        BitsAndBytesConfig,
        DataCollatorForSeq2Seq,
        Trainer,
        TrainingArguments,
        set_seed,
    )

    train, valid = load()
    if not a.tiny:
        check(
            torch.cuda.is_available(), "Colab'da Çalışma zamanı > Çalışma zamanı türünü değiştir > GPU seç."
        )
        major, minor = torch.cuda.get_device_capability()
        check((major, minor) >= (7, 0), "Bu eğitim profili için daha yeni bir GPU seçin.")
    tok = token_source(a.tokenizer)
    t, th = tokenize(tok, train)
    v, vh = tokenize(tok, valid)
    print("Token sayıları", th, vh, flush=True)
    out = Path(a.out)
    check(not out.exists(), f"{out} var. Başka çıktı klasörü seçin veya mevcut çalışmayı indirin.")
    out.mkdir(parents=True)
    set_seed(SEED)
    tiny = a.tiny
    dtype = torch.float32 if tiny else (torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16)
    probe_rows = valid
    if tiny or a.pilot:
        # Pilot seçimi eğitim/valid ayrımını korur. Nihai ölçüm bütün doğrulama kümesini kullanır.
        order = sorted(range(len(t)), key=lambda i: len(t[i]["input_ids"]), reverse=True)
        indices = [order[0]] + [i for i in range(len(t)) if i != order[0]][: 3 if tiny else 31]
        t = [t[i] for i in indices]
        subset = [i for task in ("solve", "repair") for i, row in enumerate(valid) if row["task"] == task]
        n = 1 if tiny else 4
        subset = subset[:n] + subset[-n:]
        v = [v[i] for i in subset]
        probe_rows = [valid[i] for i in subset]
    meta = {
        "base": BASE if not tiny else "CPU-test-random",
        "revision": REVISION,
        "train_sha": digest(train),
        "valid_sha": digest(valid),
        "profile": "cpu-test" if tiny else "pilot" if a.pilot else "full",
        "max_len": MAX_LEN,
        "token_histograms": [th, vh],
        "precision": str(dtype),
        "seed": SEED,
        "train_n": len(t),
        "valid_n": len(v),
        "device": "cpu" if tiny else torch.cuda.get_device_name(),
        "versions": {
            n: version(n)
            for n in (
                ["torch", "transformers", "peft", "accelerate", "huggingface_hub"]
                + ([] if tiny else ["bitsandbytes"])
            )
        },
    }
    save(out / "run.json", meta)
    if tiny:
        from transformers import Qwen3Config, Qwen3ForCausalLM

        torch.set_num_threads(2)
        model = Qwen3ForCausalLM(
            Qwen3Config(
                vocab_size=len(tok),
                hidden_size=16,
                intermediate_size=32,
                num_hidden_layers=1,
                num_attention_heads=2,
                num_key_value_heads=1,
                head_dim=8,
                max_position_embeddings=2048,
                tie_word_embeddings=True,
                eos_token_id=tok.eos_token_id,
            )
        )
    else:
        quant = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=dtype,
        )
        model = AutoModelForCausalLM.from_pretrained(
            BASE,
            revision=REVISION,
            trust_remote_code=False,
            quantization_config=quant,
            dtype=dtype,
            device_map={"": 0},
            attn_implementation="sdpa",
        )
        # No CPU offload, no training of the base weights. Keep the large frozen
        # embedding and output matrices in the compute dtype on a small GPU.
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=False)
        for part in (model.get_input_embeddings(), model.get_output_embeddings()):
            part.to(dtype=dtype)
    model.config.use_cache = False
    lora = LoraConfig(
        r=8,
        lora_alpha=16,
        lora_dropout=0.05,
        target_modules=["q_proj", "v_proj"],
        task_type="CAUSAL_LM",
        bias="none",
    )
    model = get_peft_model(model, lora)
    model.peft_config["default"].revision = REVISION if not tiny else None
    model.print_trainable_parameters()
    check(
        all("lora_" in n for n, p in model.named_parameters() if p.requires_grad),
        "temel ağırlıklar donmamış",
    )
    # Non-reentrant checkpointing works with frozen embeddings and FP16 scaling.
    args = TrainingArguments(
        output_dir=str(out / "checkpoints"),
        use_cpu=tiny,
        seed=SEED,
        data_seed=SEED,
        per_device_train_batch_size=1,
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=2 if tiny else 4,
        learning_rate=8e-5,
        weight_decay=0.01,
        warmup_ratio=0.05,
        lr_scheduler_type="cosine",
        num_train_epochs=1,
        max_grad_norm=1.0,
        optim="adamw_torch",
        fp16=dtype == torch.float16,
        bf16=dtype == torch.bfloat16,
        gradient_checkpointing=not tiny,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        logging_steps=1 if tiny or a.pilot else 10,
        eval_strategy="epoch",
        save_strategy="epoch",
        save_total_limit=1,
        save_only_model=True,
        report_to="none",
        prediction_loss_only=True,
        remove_unused_columns=False,
        dataloader_pin_memory=not tiny,
        disable_tqdm=True,
    )
    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=t,
        eval_dataset=v,
        data_collator=DataCollatorForSeq2Seq(
            tokenizer=tok, padding=True, pad_to_multiple_of=8, label_pad_token_id=-100
        ),
    )
    save(
        out / "config.json",
        {
            k: getattr(args, k)
            for k in (
                "per_device_train_batch_size",
                "gradient_accumulation_steps",
                "learning_rate",
                "num_train_epochs",
                "weight_decay",
                "warmup_ratio",
                "max_grad_norm",
                "seed",
            )
        },
    )

    # Use the same quantized weights, tokenizer and decoding policy on both sides.
    def evaluate(name):
        loss = trainer.evaluate()["eval_loss"]
        check(math.isfinite(loss), "Doğrulama kaybı sonlu değil")
        result = {"loss": loss, "perplexity": math.exp(loss)}
        result.update(probe(model, tok, probe_rows, out, name, limit=2 if tiny else 320))
        meta[name] = result
        print(name, result, flush=True)
        save(out / "run.json", meta)

    with model.disable_adapter():
        evaluate("base")
    model.train()
    trainer.train()
    check(trainer.state.global_step > 0, "Eğitim adımı yok")
    check(
        all(torch.isfinite(p).all().item() for p in model.parameters() if p.requires_grad),
        "Sonlu olmayan LoRA ağırlığı",
    )
    model.save_pretrained(out / "adapter", safe_serialization=True)
    tok.save_pretrained(out / "adapter")
    meta.update(
        steps=trainer.state.global_step,
        peak_gpu_gib=0 if tiny else round(torch.cuda.max_memory_allocated() / 2**30, 2),
    )
    save(out / "run.json", meta)
    evaluate("candidate")
    review(probe_rows, out)
    old, new = meta["base"], meta["candidate"]
    meta["eligible_for_review"] = bool(
        not (tiny or a.pilot)
        and new["loss"] < old["loss"]
        and new["math_strict"] >= old["math_strict"]
        and new["math_value"] >= old["math_value"]
        and new["hint_format"] >= old["hint_format"]
    )
    save(out / "run.json", meta)
    print("Bitti. Manuel incelemeye uygunluk", meta["eligible_for_review"], "• otomatik yayın yok.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="runs/full")
    parser.add_argument("--tokenizer", help="Çevrimdışı test için yerel Qwen3 belirteçleyicisi")
    g = parser.add_mutually_exclusive_group()
    g.add_argument("--tokens", action="store_true")
    g.add_argument("--tiny", action="store_true", help="Rastgele küçük CPU modeliyle yalnız tesisat testi")
    g.add_argument("--pilot", action="store_true", help="32 eğitim ve 8 doğrulama kaydıyla GPU denemesi")
    run(parser.parse_args())
