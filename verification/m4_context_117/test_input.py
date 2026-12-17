"""Model boundary tests use the actual M6 numerical fixtures, without a network."""
import base64
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
import unittest
from unittest.mock import patch

from PIL import Image, PngImagePlugin

from human_eye_plugin import assisted_focus as grid, prepared_review as pr
from human_eye_plugin.agent_adapters import SUPPORTED_FORMATS
from human_eye_plugin.photo_choice import photo_choice
from human_eye_plugin.review_input import model_report
from verification.m6_evidence_brief_116 import test_brief as samples
from verification import test_prepared_review as prep


def wire(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def measure(q):
    return len(wire(q.messages)) + (len(wire(q.output_schema)) if q.output_schema is not None else 0)


def decode(q, fmt):
    data = q.content[1]
    if fmt == "openai_responses":
        encoded = data["image_url"].split(",")[1]
    elif fmt == "openai_chat":
        encoded = data["image_url"]["url"].split(",")[1]
    elif fmt == "anthropic":
        encoded = data["source"]["data"]
    elif fmt == "gemini":
        encoded = data["inline_data"]["data"]
    else:
        encoded = data["data"]
    return base64.b64decode(encoded, validate=True)


def labelled(mode="RGB", orientation=1, icc=None):
    im = Image.new(mode, (192, 192))
    im.putdata([(i % 256, i // 192, (i * 11) % 256, 255) for i in range(192*192)])
    info = PngImagePlugin.PngInfo()
    info.add(b"sRGB", b"\x03")
    info.add(b"gAMA", (45455).to_bytes(4, "big"))
    info.add_text("File", "private-source.blend")
    info.add_text("User", "private-name", zip=True)
    info.add_itxt("Note", "私密来源")
    exif = Image.Exif()
    exif[274] = orientation
    exif[315] = "private-name"
    data = BytesIO()
    im.save(data, "PNG", pnginfo=info, exif=exif, icc_profile=icc)
    return data.getvalue()


def unpack(table):
    out = deepcopy(table)
    if table is not None and table.get("stations") is not None:
        col = out["stations"]
        out["stations"] = [dict(zip(col, items)) for items in zip(*col.values(), strict=True)]
    return out


class Frame(unittest.TestCase):
    box = [29, 7, 173, 116]

    def one(self, raw, ask, *, box=None, policy=grid.GRID_POLICY, **kw):
        m = grid.menu_for("private-ticket", sha256(raw).hexdigest(), box or self.box, policy=policy)
        chooser = photo_choice(ask, intent="复查起伏", **kw)
        return grid.selection(m, chooser(m,raw)), chooser.presentation

    def test_pixel_color_privacy_label_and_size(self):
        for mode in ("RGB", "RGBA"):
            original = labelled(mode)
            im = Image.open(BytesIO(original))
            for fmt in SUPPORTED_FORMATS:
                for preview in ("full", "region"):
                    for structured in (False,True):
                        def ask(q):
                            self.assertEqual(q.input_bytes,measure(q))
                            text = json.loads(q.content[0]["text"])
                            self.assertNotIn("private", str(text))
                            raw = decode(q,fmt)
                            cleaned.append(raw)
                            w = Image.open(BytesIO(raw))
                            w.load()
                            self.assertEqual(w.mode,mode)
                            self.assertEqual(set(w.info),{"srgb","gamma"})
                            self.assertEqual((w.info["gamma"],w.info["srgb"]),(.45455,3))
                            self.assertNotIn(b"private",raw)
                            self.assertNotIn("私密".encode(),raw)
                            region = preview=="region"
                            self.assertEqual(w.tobytes(), (im.crop(self.box) if region else im).tobytes())
                            self.assertEqual("frame" in text,region)
                            for k, side in enumerate(("from_left_percent","from_top_percent")):
                                offset = self.box[k] if region else 0
                                expected = [self.box[k]+(self.box[k+2]-self.box[k])*n/26
                                            for n in (5,9,13,17,21)]
                                for actual,x in zip(text[side], expected,strict=True):
                                    self.assertAlmostEqual(actual*w.size[k]/100+offset,x,delta=.0011)
                            return q.answer({"choice":"A5"} if structured else "A5")
                        with self.subTest(mode=mode,fmt=fmt,preview=preview,structured=structured):
                            cleaned=[]
                            pick,proof=self.one(original,ask,format=fmt,structured=structured,preview=preview)
                            self.assertEqual(pick["grid_xy"],[10,2])
                            self.assertEqual(proof["sha256"],sha256(cleaned[0]).hexdigest())
                            self.assertEqual(proof["png_bytes"],len(cleaned[0]))

    def test_entire_frame_and_edges(self):
        source = labelled()
        for box in ([0,0,192,192], [0,0,51,72], [95,151,192,192]):
            def ask(q):
                tile = Image.open(BytesIO(decode(q,"mcp")))
                self.assertEqual(tile.tobytes(),Image.open(BytesIO(source)).crop(box).tobytes())
                return q.answer(dict(choice="skip"))
            self.assertEqual(self.one(source,ask,preview="region",format="mcp",box=box)[0]["choice"],"skip")

    def test_old_random_layout_preserved(self):
        def ask(q):
            row=json.loads(q.content[0]["text"])["rows_top_to_bottom"]
            return q.answer({"choice":row[2][0]})
        pick,_=self.one(labelled(),ask,preview="region",policy=grid.POLICY)
        self.assertEqual(pick["grid_xy"],[4,8])

    def test_budget_bound_precedes_transport(self):
        raw=labelled()
        def ask(q):
            return q.answer({"choice":"C3"})
        _, first=self.one(raw,ask,preview="region")
        n=first["input_bytes"]
        self.assertEqual(self.one(raw,ask,preview="region",max_bytes=n)[1],first)
        with self.assertRaisesRegex(ValueError,"model_input_too_large"):
            self.one(raw,self.fail,preview="region",max_bytes=n-1)
        with self.assertRaisesRegex(ValueError,"model_input_too_large"):
            self.one(raw,self.fail,preview="full",max_bytes=n)
        for bad in (0,1.0,-10,True,{}):
            with self.assertRaisesRegex(ValueError,"invalid_model_input_limit"):
                self.one(raw,self.fail,max_bytes=bad)

    def test_malformed_input_rejected_before_ask(self):
        a=labelled()
        for bad in ("automatic",42,None):
            with self.assertRaisesRegex(ValueError,"invalid_preview"):
                self.one(a,self.fail,preview=bad)
        for raw in (a[:-3],a+b"bad",labelled(orientation=6),labelled(icc=b"other-profile")):
            for mode in ("full","region"):
                with self.assertRaises(ValueError):
                    self.one(raw,self.fail,preview=mode)
        anim=BytesIO()
        Image.new("RGB",(192,192)).save(anim,"PNG",save_all=True,
                                        append_images=[Image.new("RGB",(192,192),"red")])
        with self.assertRaises(ValueError):
            self.one(anim.getvalue(),self.fail,preview="region")

    def test_no_16bit_precision_loss_by_crop(self):
        buf=BytesIO()
        Image.new("I;16",(192,192)).save(buf,"PNG")
        with self.assertRaisesRegex(ValueError,"unsupported_preview"):
            self.one(buf.getvalue(),self.fail,preview="region")

    def test_uniform_high_resolution_preview_has_a_separate_pixel_limit(self):
        buf=BytesIO()
        Image.new("RGB",(2048,2048)).save(buf,"PNG")
        raw=buf.getvalue()
        self.assertLess(len(raw),20_000)
        for mode,pixels in (("full",2048**2), ("region",144*109)):
            with patch("human_eye_plugin.photo_choice._preview") as make:
                with self.assertRaisesRegex(ValueError,"model_preview_too_many_pixels"):
                    self.one(raw,self.fail,preview=mode,max_pixels=pixels-1,max_bytes=80_000)
                make.assert_not_called()
            def accept(question):
                self.assertEqual(question.image_pixels,pixels)
                self.assertEqual(measure(question),question.input_bytes)
                return question.answer({"choice":"C3"})
            self.one(raw,accept,preview=mode,max_pixels=pixels,max_bytes=80_000)
            with self.assertRaisesRegex(ValueError,"model_input_too_large"):
                self.one(raw,self.fail,preview=mode,max_pixels=pixels,max_bytes=1)

    def test_pixel_limit_validation_and_prepared_forwarding(self):
        for bad in (0,-1,True,"400",2.25):
            with self.assertRaisesRegex(ValueError,"invalid_pixel_limit"):
                photo_choice(self.fail,intent="inspect",max_pixels=bad)
        owner=prep.Preparation()
        owner.setUp()
        self.addCleanup(owner.doCleanups)
        with self.assertRaisesRegex(ValueError,"model_preview_too_many_pixels"):
            owner.prepare(preview="region",ask=self.fail,max_pixels=1)
        self.assertEqual(owner.calls,[])


class Report(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        samples.SnapshotViews.setUpClass()
        data = samples.SnapshotViews
        base=samples.base
        cls.trials = [data.now, data.bounded, data.wrong,
            base.summary(base.capture(base.mesh(),profile=False)),
            base.summary(dict(base.capture(base.mesh()),live_sha256="0"*64))]

    def load(self, values):
        return samples.invoke(samples.owner_reply(values,10 if values["current"] else 0))

    def test_every_format_emits_no_photo_no_path_and_same_facts(self):
        for n in self.trials:
            b=self.load(n)
            for fmt in SUPPORTED_FORMATS:
                q=model_report(b,format=fmt)
                self.assertEqual(q.image_pixels,0)
                self.assertEqual(len(q.messages),1)
                self.assertEqual(len(q.content),1)
                self.assertEqual(q.input_bytes,measure(q))
                self.assertIsNone(q.output_schema)
                value=json.loads(q.content[0]["text"])
                for k in ("status","reason","health","read_only","geometry_edit_authorized",
                          "writes","trial_authorized","primary","reference","estimate"):
                    self.assertEqual(value[k],b.summary()[k])
                for item in ("private","image_url","sha256","ticket","world_m","menu_id","session_id"):
                    self.assertNotIn(item,str(q.messages))
                if n["current"] is None:
                    self.assertEqual(value["available"],[])
                if n["reference"] is None:
                    self.assertNotIn("reference",value["available"])

    def test_all_values_exact_no_repeated_topics(self):
        for n in self.trials:
            b=self.load(n)
            q=model_report(b,"stations","reference","limits","stations")
            self.assertEqual(q.messages,model_report(b,"limits","stations","reference").messages)
            facts=json.loads(q.content[0]["text"])
            self.assertEqual(unpack(facts.get("current")),n["current"])
            self.assertEqual(unpack(facts["reference"]),n["reference"])
            self.assertEqual(facts["estimate"],n["estimate"])
            if n["current"] is not None:
                self.assertEqual(facts["current"]["primary_index"],b.summary()["primary"]["index"])
                self.assertEqual(facts["chord_is_target"],False)
            if n["estimate"] is not None:
                self.assertEqual(facts["estimate"]["kind"],"analytical_only")
                self.assertIn("未授权",facts["reading"])
            for topic in ("reference","limits"):
                page=json.loads(model_report(b,topic).content[0]["text"])
                self.assertEqual(page["primary"],b.summary()["primary"])
                if n["estimate"] is not None:
                    if topic=="reference":
                        self.assertNotIn("peak_mm",page["estimate"])
                    else:
                        self.assertNotIn("station_depth_change_mm",page["estimate"])

    def test_budget_is_exact_no_partial_or_invented_values(self):
        b=self.load(self.trials[1])
        q=model_report(b,"limits")
        exact=measure(q)
        self.assertEqual(q.messages,model_report(b,"limits",max_bytes=exact).messages)
        with self.assertRaisesRegex(ValueError,"model_input_too_large"):
            model_report(b,"limits",max_bytes=exact-1)
        for topic in ("vertices",None,"a","",["stations"]):
            with self.assertRaisesRegex(ValueError,"unknown_brief_topic"):
                model_report(b,topic)
        q.messages.clear()
        self.assertEqual(exact,measure(model_report(b,"limits")))

    def test_detached_same_instance_focus_only_after_success(self):
        owner=prep.Preparation()
        owner.setUp()
        self.addCleanup(owner.doCleanups)
        pending=owner.prepare(preview="region",ask=lambda q:q.answer(dict(choice="B4")))
        receipt=pending.receipt()
        self.assertEqual(receipt["presentation"]["view"],"region")
        self.assertNotEqual(receipt["presentation"]["sha256"],receipt["photo_sha256"])
        with self.assertRaisesRegex(ValueError,"review_not_completed"):
            pending.model_input()
        b=self.load(self.trials[0])
        def once(**kw):
            owner.fake_live(**kw)
            return b
        with patch.object(pr,"review_brief",once):
            pending.review_brief(**owner.args,**owner.live)
        first=pending.model_input()
        first.content.clear()
        for topic in [(), ("stations",), ("limits",)]:
            value=json.loads(pending.model_input(*topic).content[0]["text"])
            self.assertEqual(value["focus"],pending.summary()["focus"])
            self.assertEqual(value["focus"]["choice"],"B4")
            self.assertNotIn(receipt["photo_sha256"],str(value))
        with patch.object(pr.os,"getpid",return_value=0), self.assertRaisesRegex(ValueError,"different_owner"):
            pending.model_input()
        self.assertEqual(len(owner.calls),1)
