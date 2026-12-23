package ac.mvr.phone.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.view.View
import android.widget.RemoteViews
import ac.mvr.phone.MainActivity
import ac.mvr.phone.R
import ac.mvr.phone.logic.mailSyncAge
import ac.mvr.phone.logic.mailWhen
import ac.mvr.phone.logic.visibleMessages
import ac.mvr.phone.net.MailState
import ac.mvr.phone.net.Palette
import ac.mvr.phone.net.parseMail
import ac.mvr.phone.net.parsePalette
import ac.mvr.phone.state.Prefs
import ac.mvr.phone.store
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import kotlinx.coroutines.launch

class MailWidgetProvider : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        MailWidget.update(context)
    }

    override fun onEnabled(context: Context) {
        MailWidget.update(context)
    }

    override fun onReceive(context: Context, intent: Intent) {
        super.onReceive(context, intent)
        if (intent.action != MailWidget.ACTION_REFRESH) return
        val store = context.store
        val pending = goAsync()
        store.scope.launch {
            try {
                store.mail.adopt(runCatching { store.bridge.mail() }.getOrNull())
            } finally {
                pending.finish()
            }
        }
    }
}

object MailWidget {
    const val ACTION_REFRESH = "ac.mvr.phone.widget.MailWidget.REFRESH"

    fun update(context: Context, state: MailState? = null, palette: Palette? = null) {
        val prefs = Prefs(context)
        val current = state ?: prefs.lastMail?.let { runCatching { parseMail(it) }.getOrNull() }
        val colors = palette ?: prefs.lastMailPalette?.let { runCatching { parsePalette(it) }.getOrNull() } ?: Palette()
        val manager = AppWidgetManager.getInstance(context)
        val ids = manager.getAppWidgetIds(ComponentName(context, MailWidgetProvider::class.java))
        for (id in ids) manager.updateAppWidget(id, render(context, current, prefs.mailFolders.value, colors))
    }

    private fun open(context: Context, mailId: String?): PendingIntent {
        val intent = Intent(context, MainActivity::class.java)
            .putExtra("screen", "mail")
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        if (mailId != null) intent.putExtra("mailId", mailId)
        return PendingIntent.getActivity(context, (mailId ?: "mail").hashCode(), intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    }

    private fun refreshIntent(context: Context): PendingIntent =
        PendingIntent.getBroadcast(
            context,
            3,
            Intent(context, MailWidgetProvider::class.java).setAction(ACTION_REFRESH),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

    private fun color(hex: String, fallback: Int): Int = runCatching { Color.parseColor(hex) }.getOrDefault(fallback)

    private fun render(context: Context, state: MailState?, selected: Set<String>, palette: Palette): RemoteViews {
        val views = RemoteViews(context.packageName, R.layout.mail_widget)
        val surface = color(palette.surface, 0xFF131313.toInt())
        val onSurface = color(palette.onSurface, 0xFFE2E2E2.toInt())
        val variant = color(palette.onSurfaceVariant, 0xFFC6C6C6.toInt())
        val outline = color(palette.outline, 0xFF909090.toInt())
        val primary = color(palette.primary, 0xFFC5C5C5.toInt())

        views.setInt(R.id.mail_widget, "setBackgroundColor", surface)
        views.setTextColor(R.id.mail_title, variant)
        views.setTextColor(R.id.mail_footer, outline)

        val messages = state?.visibleMessages(selected).orEmpty()
        val unread = messages.count { it.unread }
        val needsAuth = state?.needsAuth == true

        views.setTextViewText(R.id.mail_count, if (needsAuth || unread == 0) "" else if (unread == 1) "1 unread" else "$unread unread")
        views.setTextColor(R.id.mail_count, primary)

        val now = System.currentTimeMillis()
        val zone = ZoneId.systemDefault()
        val today = Instant.ofEpochMilli(now).atZone(zone).toLocalDate()
        val rows = listOf(
            Row(R.id.mail_row1, R.id.mail_from1, R.id.mail_subject1, R.id.mail_time1),
            Row(R.id.mail_row2, R.id.mail_from2, R.id.mail_subject2, R.id.mail_time2),
            Row(R.id.mail_row3, R.id.mail_from3, R.id.mail_subject3, R.id.mail_time3),
        )
        messages.take(3).forEachIndexed { index, message ->
            val row = rows[index]
            views.setViewVisibility(row.container, View.VISIBLE)
            views.setTextViewText(row.from, message.from.ifBlank { "(no sender)" })
            views.setTextViewText(row.subject, message.subject)
            views.setTextViewText(row.time, mailWhen(message.date, today, zone))
            views.setTextColor(row.from, onSurface)
            views.setTextColor(row.subject, if (message.unread) onSurface else variant)
            views.setTextColor(row.time, outline)
            views.setFloat(row.container, "setAlpha", if (needsAuth) 0.5f else 1f)
            views.setOnClickPendingIntent(row.container, open(context, message.id))
        }
        for (index in messages.take(3).size until 3) {
            views.setViewVisibility(rows[index].container, View.GONE)
        }

        views.setTextViewText(R.id.mail_footer, if (needsAuth) "sign in on desktop" else mailSyncAge(state?.syncedAt, now))
        views.setOnClickPendingIntent(R.id.mail_title, open(context, null))
        views.setOnClickPendingIntent(R.id.mail_count, open(context, null))
        views.setOnClickPendingIntent(R.id.mail_footer, open(context, null))
        views.setTextColor(R.id.mail_refresh, outline)
        views.setOnClickPendingIntent(R.id.mail_refresh, refreshIntent(context))
        return views
    }

    private data class Row(val container: Int, val from: Int, val subject: Int, val time: Int)
}
