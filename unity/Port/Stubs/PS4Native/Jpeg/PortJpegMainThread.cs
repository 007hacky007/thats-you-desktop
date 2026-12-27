// Unity can only decode an image on the main thread, but the game calls the PS4 JPEG decoder from a
// worker thread. Run() hands the work to the next frame and waits for it.

using System;
using System.Collections.Concurrent;
using System.Threading;
using UnityEngine;

public sealed class PortJpegMainThread : MonoBehaviour
{
    private static readonly ConcurrentQueue<Action> Queue = new ConcurrentQueue<Action>();
    private static Thread s_main;

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
    private static void Install()
    {
        s_main = Thread.CurrentThread;
        Application.onBeforeRender -= Pump;
        Application.onBeforeRender += Pump;
        var go = new GameObject("PortJpeg") { hideFlags = HideFlags.HideInHierarchy | HideFlags.DontSave };
        DontDestroyOnLoad(go);
        go.AddComponent<PortJpegMainThread>();
    }

    public static bool Run(Action work)
    {
        if (Thread.CurrentThread == s_main)
        {
            work();
            return true;
        }
        var done = new ManualResetEvent(false);
        Queue.Enqueue(() =>
        {
            try { work(); }
            finally { done.Set(); }
        });
        bool ran = done.WaitOne(5000);
        if (!ran)
            Debug.LogWarning("[PortJpeg] main-thread decode work timed out");
        return ran;
    }

    private static void Pump()
    {
        Action work;
        while (Queue.TryDequeue(out work))
            work();
    }

    private void Update()
    {
        Pump();
    }
}
