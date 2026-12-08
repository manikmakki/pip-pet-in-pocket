package org.pipcompanion.android

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.view.Gravity
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import org.json.JSONObject

internal data class WebSource(val title:String,val url:String,val read:Boolean)
internal data class WebPresentation(val query:String,val phase:String,val sources:List<WebSource>)

// In-window native controls preserve foreground conversation authority. Only
// an explicit source tap opens the user's browser; no embedded WebView, page
// scripts, remote images, previews or automatic external navigation.
internal class WebPanel(context:Context):LinearLayout(context) {
    private val density=resources.displayMetrics.density
    private val title=TextView(context)
    private val query=TextView(context)
    private val sources=LinearLayout(context).apply { orientation=VERTICAL }
    private var shown:WebPresentation?=null
    private var dismissedQuery:String?=null
    private var speaking=false
    private var completed=false
    private var sourceCount=0
    private var readCount=0
    var dismissAction:()->Unit={}
    init {
        orientation=VERTICAL;setPadding(dp(12),dp(10),dp(12),dp(10));setBackgroundColor(Color.argb(242,12,18,28));visibility=GONE
        val row=LinearLayout(context).apply { gravity=Gravity.CENTER_VERTICAL }
        title.setTextColor(Color.WHITE);title.textSize=18f;title.accessibilityLiveRegion=ACCESSIBILITY_LIVE_REGION_POLITE
        row.addView(title,LayoutParams(0,-2,1f))
        row.addView(Button(context).apply { setText(R.string.web_dismiss);contentDescription=context.getString(R.string.web_dismiss_accessibility);setOnClickListener { dismiss();dismissAction() } })
        query.setTextColor(Color.LTGRAY);query.textSize=14f
        addView(row);addView(query)
        addView(ScrollView(context).apply { isFillViewport=false;addView(sources) },LayoutParams(-1,0,1f))
    }
    private fun dp(value:Int)=(value*density).toInt()
    fun render(value:WebPresentation?) {
        if (value==null) { clear();return }
        if (value.phase=="searching"&&shown?.query!=value.query) { dismissedQuery=null;speaking=false;completed=false }
        shown=value
        if (dismissedQuery==value.query) return
        visibility=VISIBLE;title.setText(when (value.phase) {
            "searching"->R.string.web_searching
            "reading"->R.string.web_reading
            else->if (value.sources.isEmpty()) R.string.web_no_results else R.string.web_thinking
        });query.text=value.query
        sources.removeAllViews();sourceCount=value.sources.size;readCount=value.sources.count { it.read }
        for (source in value.sources) {
            sources.addView(Button(context).apply {
                text=context.getString(if (source.read) R.string.web_source_read else R.string.web_source_snippet,source.title.ifBlank { Uri.parse(source.url).host?:source.url },source.url)
                isAllCaps=false;gravity=Gravity.START;minHeight=dp(56)
                setOnClickListener { open(source.url) }
            },LayoutParams(-1,-2))
        }
    }
    private fun open(raw:String) {
        val safe=try { WebPolicy.url(raw).toString() } catch (_:Exception) { return }
        try { context.startActivity(Intent(Intent.ACTION_VIEW,Uri.parse(safe)).addCategory(Intent.CATEGORY_BROWSABLE)) }
        catch (_:ActivityNotFoundException) { Toast.makeText(context,R.string.web_no_browser,Toast.LENGTH_SHORT).show() }
    }
    fun voiceState(state:String) {
        if (shown==null||visibility!=VISIBLE) return
        if (state=="speaking") speaking=true
        if (state=="idle"&&speaking) {
            completed=true;title.setText(if (sourceCount>0) R.string.web_found else R.string.web_complete)
        }
    }
    fun dismiss() { dismissedQuery=shown?.query;visibility=GONE;sources.removeAllViews();query.text="" }
    fun clear() { visibility=GONE;shown=null;dismissedQuery=null;speaking=false;completed=false;sourceCount=0;readCount=0;sources.removeAllViews();query.text="" }
    fun inspect()=JSONObject().put("visible",visibility==VISIBLE).put("sources",sourceCount).put("pages",readCount).put("completed",completed)
}
