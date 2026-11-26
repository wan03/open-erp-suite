// Headless driver for DGII's pre-validation tool (DGII.PreValidado.exe, .NET 2.0 WinForms).
// It opens the tool's form, fills the same fields a user would, runs the tool's own
// verification, and prints the tool's result. Our code (LGPL-3); the tool itself is DGII's.
using System; using System.Reflection; using System.Windows.Forms;
class Prevalidate {
  const BindingFlags F = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;
  static object Get(object o, string n) { return o.GetType().GetField(n, F).GetValue(o); }
  static void Set(object o, string n, object v) { o.GetType().GetField(n, F).SetValue(o, v); }
  [STAThread] static int Main(string[] a) {
    if (a.Length < 5) { Console.Error.WriteLine("usage: prevalidate <606|607|608|609|612|613> <rnc> <AAAAMM> <file> [itbis] [itbis_ret] [monto]"); return 2; }
    if (!System.IO.File.Exists(a[4])) { Console.Error.WriteLine("no such file: " + a[4]); return 2; }
    var t = Assembly.LoadFrom(a[0]).GetType("DGII.PreValidado.frm_Verified");
    var form = (Form)Activator.CreateInstance(t);
    int rc = 3;
    var timer = new Timer { Interval = 300 };
    timer.Tick += (s, e) => {
      timer.Stop();
      try {
        var cb = (ComboBox)Get(form, "_cbFormato"); int idx = -1;
        for (int i = 0; i < cb.Items.Count; i++) if (cb.GetItemText(cb.Items[i]).StartsWith(a[1] + " ")) idx = i;
        if (idx < 0) { Console.Error.WriteLine("format not offered by the tool: " + a[1]); rc = 2; Application.Exit(); return; }
        cb.SelectedIndex = idx;
        ((TextBox)Get(form, "_txtRnc")).Text = a[2];
        ((TextBox)Get(form, "_txtPeriodo")).Text = a[3];
        ((TextBox)Get(form, "_txtpath")).Text = a[4];
        Set(form, "strm", System.IO.File.OpenRead(a[4]));
        if (a.Length > 5) ((TextBox)Get(form, "_txtITBIFac")).Text = a[5];
        if (a.Length > 6) ((TextBox)Get(form, "_txtITBISRet")).Text = a[6];
        if (a.Length > 7) ((TextBox)Get(form, "_txtMontoFac")).Text = a[7];
        if (!(bool)t.GetMethod("Validar_Datos", F).Invoke(form, null)) {
          Console.WriteLine("REJECTED (form data): " + ((TextBox)Get(form, "_txtError")).Text); rc = 1; Application.Exit(); return;
        }
        Set(form, "intFormato", int.Parse(a[1]));
        try { t.GetMethod("Verified_Data", F).Invoke(form, null); }  // the tool's own verification, synchronously
        catch (TargetInvocationException ex) when (ex.InnerException is System.ComponentModel.Win32Exception) {
          // On Windows the tool opens its error report in the default text editor. There is none here;
          // the errors are already collected on the form.
        }
        int errors = (int)Get(form, "CantidadErrores");
        string status = ((Label)Get(form, "_lblDetalleBarra")).Text;
        bool canSave = ((Button)Get(form, "_btnGuardar")).Visible;
        string catchMsg = (string)Get(form, "strErrorCatch");
        Console.WriteLine("status: " + status);
        Console.WriteLine("errors: " + errors);
        string txt = ((TextBox)Get(form, "_txtError")).Text.Trim();
        if (txt.Length > 0) Console.WriteLine(txt);
        if (!string.IsNullOrEmpty(catchMsg)) Console.WriteLine("tool exception: " + catchMsg);
        if (errors > 0) rc = 1;
        else if (canSave && string.IsNullOrEmpty(catchMsg)) rc = 0;
        else rc = 4;  // every row passed, but the tool's summary step failed (seen with multi-row files under Mono)
        Console.WriteLine(rc == 0 ? "ACCEPTED" : rc == 1 ? "REJECTED" : "ROWS ACCEPTED, SUMMARY STEP FAILED (not a verdict on the file)");
      } catch (Exception ex) { Console.Error.WriteLine("harness error: " + (ex.InnerException ?? ex)); rc = 3; }
      Application.Exit();
    };
    form.Shown += (s, e) => timer.Start();
    Application.Run(form);
    return rc;
  }
}
