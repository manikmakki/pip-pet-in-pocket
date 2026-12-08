// SPDX-License-Identifier: GPL-3.0-only
// Port of Piper 1.8.0 voice.py, phonemize_espeak.py and phoneme_ids.py for the
// fixed English Amy configuration. Upstream source/notices: licenses/tts.
package org.pipcompanion.android

import org.json.JSONArray
import org.json.JSONObject
import java.text.Normalizer

internal class AmyPhonemes(config:JSONObject,private val clauses:(String)->String) {
    private val idMap=config.getJSONObject("phoneme_id_map")
    init {
        require(config.getJSONObject("audio").getInt("sample_rate")==16000 && config.getJSONObject("espeak").getString("voice")=="en-us")
        require(config.optInt("num_speakers",1)==1 && config.optString("phoneme_type","espeak")=="espeak")
        val inference=config.getJSONObject("inference")
        require(inference.getDouble("noise_scale")==.667 && inference.getDouble("length_scale")==1.0 && inference.getDouble("noise_w")==.8)
    }
    private fun points(text:String)=text.codePoints().toArray().map { String(Character.toChars(it)) }
    fun phonemes(text:String):List<List<String>> {
        val parts=mutableListOf<String>();var at=0
        for (match in Regex("(\\[\\[[^\n]*?\\]\\])").findAll(text)) {
            parts.add(text.substring(at,match.range.first));parts.add(match.value);at=match.range.last+1
        };parts.add(text.substring(at))
        val sentences=mutableListOf<MutableList<String>>();var previousRaw=false
        for ((i,part) in parts.withIndex()) {
            if (part.startsWith("[[")) {
                previousRaw=true;if (sentences.isEmpty()) sentences.add(mutableListOf())
                if (i>0&&parts[i-1].endsWith(" ")) sentences.last().add(" ")
                sentences.last().addAll(points(part.substring(2,part.length-2).trim { LocalVoice.pythonSpace(it.code) }))
                if (i<parts.lastIndex&&parts[i+1].startsWith(" ")) sentences.last().add(" ")
                continue
            }
            val produced=mutableListOf<MutableList<String>>();var sentence=mutableListOf<String>()
            val blocks=JSONArray(clauses(part));require(blocks.length()<=1024)
            for (j in 0 until blocks.length()) {
                val block=blocks.getJSONObject(j);val punctuation=block.getString("terminator")
                var phones=block.getString("phones").replace(Regex("\\([^)]+\\)"),"")+punctuation
                if (punctuation in listOf(",",":",";")) phones+=" "
                sentence.addAll(points(Normalizer.normalize(phones,Normalizer.Form.NFD)))
                if (block.getBoolean("end_sentence")) { produced.add(sentence);sentence=mutableListOf() }
            }
            if (sentence.isNotEmpty()) produced.add(sentence)
            if (previousRaw&&produced.isNotEmpty()) { sentences.last().addAll(produced.removeAt(0)) }
            sentences.addAll(produced);previousRaw=false
        }
        if (sentences.isNotEmpty()&&sentences.last().isEmpty()) sentences.removeAt(sentences.lastIndex)
        return sentences
    }
    fun ids(phonemes:List<String>):LongArray {
        val ids=mutableListOf<Long>()
        fun add(key:String) { val values=idMap.getJSONArray(key);for (i in 0 until values.length()) ids.add(values.getLong(i)) }
        add("^");add("_")
        for (phoneme in phonemes) { if (!idMap.has(phoneme)) continue;add(phoneme);add("_") }
        add("$");require(ids.size<=16000);return ids.toLongArray()
    }
}
