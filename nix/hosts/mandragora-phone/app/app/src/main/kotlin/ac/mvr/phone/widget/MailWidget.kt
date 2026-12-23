package ac.mvr.phone.widget

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.os.Bundle
import android.text.SpannableString
import android.text.style.StyleSpan
import android.view.View
import android.widget.RemoteViews
import ac.mvr.phone.MainActivity
import ac.mvr.phone.R
import ac.mvr.phone.logic.MailFit
import ac.mvr.phone.logic.mailSynced
import ac.mvr.phone.logic.mailWhen
import ac.mvr.phone.logic.mailWidgetFit
import ac.mvr.phone.logic.senderName
import ac.mvr.phone.net.MAIL_INBOX
import ac.mvr.phone.net.MailMessage
import ac.mvr.phone.net.MailState
import ac.mvr.phone.net.Palette
import ac.mvr.phone.net.parseMail
import ac.mvr.phone.net.parsePalette
import ac.mvr.phone.state.Prefs
import ac.mvr.phone.store
import java.time.LocalDate
import java.time.ZoneId
import kotlinx.coroutines.launch

class MailWidgetProvider : AppWidgetProvider() {
    // Android asks every half hour, after a reboot and when one is placed: draw what is known, then look again.
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        MailWidget.update(context)
        context.store.scope.launch { context.store.mail.load() }
    }

    override fun onAppWidgetOptionsChanged(context: Context, manager: AppWidgetManager, id: Int, options: Bundle) {
        MailWidget.update(context)
    }

    override fun onReceive(context: Context, intent: Intent) {
        super.onReceive(context, intent)
        if (intent.action == MailWidget.ACTION_REFRESH) context.store.scope.launch { context.store.mail.sync() }
    }
}

object MailWidget {
    const val ACTION_REFRESH = "ac.mvr.phone.widget.MailWidget.REFRESH"

    /** Draws every placed widget from the last answer kept on the phone; [note] takes the footer when there is something to say. */
    fun update(context: Context, note: String? = null) {
        val manager = AppWidgetManager.getInstance(context)
        val ids = manager.getAppWidgetIds(ComponentName(context, MailWidgetProvider::class.java))
        if (ids.isEmpty()) return
        val prefs = Prefs(context)
        val state = prefs.lastMail?.let { runCatching { parseMail(it) }.getOrNull() }
        val palette = prefs.lastMailPalette?.let { parsePalette(it) } ?: Palette()
        for (id in ids) {
            val height = manager.getAppWidgetOptions(id).getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT)
            manager.updateAppWidget(id, render(context, state, palette, mailWidgetFit(height), note))
        }
    }

    internal fun render(context: Context, state: MailState?, palette: Palette, fit: MailFit, note: String?): RemoteViews {
        val zone = ZoneId.systemDefault()
        val today = LocalDate.now(zone)
        val views = RemoteViews(context.packageName, R.layout.mail_widget)
        val folder = state?.folder ?: MAIL_INBOX
        val unread = if (state == null || state.needsAuth) 0 else state.unread

        views.setInt(R.id.mail_background, "setColorFilter", tone(palette.surface))
        views.setTextViewText(R.id.mail_title, if (folder == MAIL_INBOX) context.getString(R.string.mail_widget_title) else folder)
        views.setTextColor(R.id.mail_title, tone(palette.onSurfaceVariant))
        views.setTextViewText(R.id.mail_count, unread.toString())
        views.setTextColor(R.id.mail_count, tone(palette.onSurface))
        views.setTextColor(R.id.mail_unread, tone(palette.onSurfaceVariant))
        views.setViewVisibility(R.id.mail_unread_group, if (unread > 0) View.VISIBLE else View.GONE)
        views.setInt(R.id.mail_refresh, "setColorFilter", tone(palette.primary))
        views.setOnClickPendingIntent(R.id.mail_refresh, refresh(context))

        val shown = state?.messages.orEmpty().take(fit.rows)
        views.removeAllViews(R.id.mail_rows)
        shown.forEach { views.addView(R.id.mail_rows, row(context, it, palette, state?.needsAuth == true, mailWhen(it.date, today, zone))) }
        views.setViewVisibility(R.id.mail_empty, if (shown.isEmpty()) View.VISIBLE else View.GONE)
        views.setTextViewText(R.id.mail_empty, emptyWords(state))
        views.setTextColor(R.id.mail_empty, tone(palette.onSurfaceVariant))

        val words = footerWords(state, note, today, zone)
        listOf(R.id.mail_footer to fit.footer, R.id.mail_note to !fit.footer).forEach { (id, used) ->
            views.setTextViewText(id, words)
            views.setTextColor(id, tone(palette.outline))
            views.setViewVisibility(id, if (used) View.VISIBLE else View.GONE)
        }
        views.setViewVisibility(R.id.mail_footer_line, if (fit.footer) View.VISIBLE else View.GONE)
        views.setInt(R.id.mail_footer_line, "setColorFilter", tone(palette.outlineVariant))
        listOf(R.id.mail_title, R.id.mail_unread_group, R.id.mail_note, R.id.mail_empty, R.id.mail_footer).forEach { views.setOnClickPendingIntent(it, open(context, null)) }
        return views
    }

    private fun footerWords(state: MailState?, note: String?, today: LocalDate, zone: ZoneId): String {
        val synced = if (state == null) "" else mailSynced(state.syncedAt, today, zone)
        return note ?: if (state?.needsAuth == true) "sign in on the desktop · $synced" else synced
    }

    private fun emptyWords(state: MailState?): String = if (state == null) "waiting for the desktop" else "nothing in this folder"

    private fun row(context: Context, message: MailMessage, palette: Palette, stale: Boolean, time: String): RemoteViews {
        val views = RemoteViews(context.packageName, R.layout.mail_widget_row)
        val loud = message.unread && !stale
        val from = SpannableString(senderName(message.from))
        if (loud) from.setSpan(StyleSpan(Typeface.BOLD), 0, from.length, 0)
        views.setTextViewText(R.id.mail_from, from)
        views.setTextViewText(R.id.mail_subject, message.subject)
        views.setTextViewText(R.id.mail_time, time)
        views.setTextColor(R.id.mail_from, tone(if (stale) palette.outline else palette.onSurface))
        views.setTextColor(R.id.mail_subject, tone(if (stale) palette.outline else if (loud) palette.onSurface else palette.onSurfaceVariant))
        views.setTextColor(R.id.mail_time, tone(palette.outline))
        views.setInt(R.id.mail_line, "setColorFilter", tone(palette.outlineVariant))
        views.setInt(R.id.mail_dot, "setColorFilter", tone(palette.primary))
        views.setViewVisibility(R.id.mail_dot, if (loud) View.VISIBLE else View.GONE)
        views.setOnClickPendingIntent(R.id.mail_row, open(context, message.id))
        return views
    }

    private fun open(context: Context, mailId: String?): PendingIntent {
        val intent = Intent(context, MainActivity::class.java)
            .putExtra("screen", "mail")
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        if (mailId != null) intent.putExtra("mailId", mailId)
        return PendingIntent.getActivity(context, (mailId ?: "mail").hashCode(), intent, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    }

    private fun refresh(context: Context): PendingIntent = PendingIntent.getBroadcast(
        context,
        0,
        Intent(context, MailWidgetProvider::class.java).setAction(ACTION_REFRESH),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    private fun tone(hex: String): Int = runCatching { Color.parseColor(hex) }.getOrDefault(Color.GRAY)
}
