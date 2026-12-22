using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;

[assembly: AssemblyTitle("BRAINING One-Click Setup")]
[assembly: AssemblyDescription("Windows bootstrap for the BRAINING portable project")]
[assembly: AssemblyCompany("BRAINING")]
[assembly: AssemblyProduct("BRAINING")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

internal static class Program
{
    private static int Main(string[] args)
    {
        Console.OutputEncoding = new UTF8Encoding(false);
        Console.Title = "BRAINING 一鍵安裝";

        string projectRoot = AppDomain.CurrentDomain.BaseDirectory;
        string script = Path.Combine(projectRoot, "scripts", "windows_bootstrap.ps1");
        if (!File.Exists(script))
        {
            Console.Error.WriteLine("找不到 scripts\\windows_bootstrap.ps1。");
            Console.Error.WriteLine("請把 BRAINING_Setup.exe 放在完整專案的根目錄。");
            PauseOnError(args);
            return 2;
        }

        try
        {
            string powershell = Path.Combine(
                Environment.SystemDirectory,
                "WindowsPowerShell",
                "v1.0",
                "powershell.exe"
            );
            var commandArguments = new List<string>
            {
                "-NoLogo",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                script,
            };
            commandArguments.AddRange(args);

            var process = Process.Start(new ProcessStartInfo
            {
                FileName = powershell,
                Arguments = JoinArguments(commandArguments),
                WorkingDirectory = projectRoot,
                UseShellExecute = false,
            });
            if (process == null)
            {
                throw new InvalidOperationException("無法啟動 Windows PowerShell。");
            }
            process.WaitForExit();
            if (process.ExitCode != 0)
            {
                Console.Error.WriteLine();
                Console.Error.WriteLine("BRAINING 安裝未完成，錯誤碼：" + process.ExitCode);
                PauseOnError(args);
            }
            return process.ExitCode;
        }
        catch (Exception exception)
        {
            Console.Error.WriteLine("無法啟動 BRAINING 安裝：" + exception.Message);
            PauseOnError(args);
            return 3;
        }
    }

    private static string JoinArguments(IEnumerable<string> arguments)
    {
        var result = new StringBuilder();
        foreach (string argument in arguments)
        {
            if (result.Length > 0)
            {
                result.Append(' ');
            }
            result.Append(QuoteArgument(argument));
        }
        return result.ToString();
    }

    private static string QuoteArgument(string argument)
    {
        if (argument.Length > 0 && argument.IndexOfAny(new[] { ' ', '\t', '"' }) < 0)
        {
            return argument;
        }

        var quoted = new StringBuilder("\"");
        int backslashes = 0;
        foreach (char character in argument)
        {
            if (character == '\\')
            {
                backslashes++;
                continue;
            }
            if (character == '"')
            {
                quoted.Append('\\', backslashes * 2 + 1);
                quoted.Append('"');
                backslashes = 0;
                continue;
            }
            quoted.Append('\\', backslashes);
            backslashes = 0;
            quoted.Append(character);
        }
        quoted.Append('\\', backslashes * 2);
        quoted.Append('"');
        return quoted.ToString();
    }

    private static void PauseOnError(string[] args)
    {
        if (Console.IsInputRedirected)
        {
            return;
        }
        foreach (string argument in args)
        {
            if (string.Equals(argument, "-NoPause", StringComparison.OrdinalIgnoreCase))
            {
                return;
            }
        }
        Console.Error.WriteLine("按任意鍵關閉視窗……");
        Console.ReadKey(true);
    }
}
